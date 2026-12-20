using System.IO.Pipes;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using DarkMatter.Endpoint.Service;
using DarkMatter.Endpoint.Service.Collectors;
using DarkMatter.Endpoint.Service.Ipc;
using DarkMatter.Endpoint.Service.Storage;
using DarkMatter.Endpoint.Service.Sync;
using DarkMatter.Endpoint.Shared;
using Microsoft.Extensions.Logging.Abstractions;

namespace DarkMatter.Endpoint.Tests;

public class EndpointAgentTests
{
    private sealed class StubHttpHandler : HttpMessageHandler
    {
        private readonly Func<HttpRequestMessage, HttpResponseMessage> _handler;
        public StubHttpHandler(Func<HttpRequestMessage, HttpResponseMessage> handler) => _handler = handler;
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
            => Task.FromResult(_handler(request));
    }

    [Fact]
    public void CredentialProtector_Encrypts_And_RoundTrips()
    {
        const string secret = "dkm_ep_super_secret_credential_12345";
        var cipher = CredentialProtector.Protect(secret, DataProtectionScope.CurrentUser);
        Assert.NotEqual(secret, cipher);
        Assert.DoesNotContain(secret, cipher);
        Assert.Equal(secret, CredentialProtector.Unprotect(cipher));
    }

    [Fact]
    public void ServerUrlValidator_Enforces_Https_In_Production()
    {
        var (okHttp, _, errHttp) = ServerUrlValidator.Validate("http://192.168.1.10:8000", allowInsecureDevHttp: false);
        Assert.False(okHttp);
        Assert.Contains("HTTPS", errHttp);

        var (okHttps, normHttps, _) = ServerUrlValidator.Validate("https://192.168.1.10:8443/", allowInsecureDevHttp: false);
        Assert.True(okHttps);
        Assert.Equal("https://192.168.1.10:8443", normHttps);

        var (okDev, normDev, _) = ServerUrlValidator.Validate("http://127.0.0.1:8000/", allowInsecureDevHttp: true);
        Assert.True(okDev);
        Assert.Equal("http://127.0.0.1:8000", normDev);
    }

    [Fact]
    public async Task LocalTelemetryStore_Preserves_Fifo_Deduplicates_And_Retries()
    {
        var tempDir = Path.Combine(Path.GetTempPath(), $"dm_store_{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        var dbPath = Path.Combine(tempDir, "test_agent.db");

        try
        {
            using var store = new LocalTelemetryStore(dbPath, DataProtectionScope.CurrentUser);
            var e1 = new TelemetryEventDto { EventId = "evt-1", Timestamp = "2026-12-20T10:00:00Z", Action = "create", CollectionSource = "test" };
            var e2 = new TelemetryEventDto { EventId = "evt-2", Timestamp = "2026-12-20T10:00:01Z", Action = "modify", CollectionSource = "test" };

            Assert.True(await store.EnqueueEventAsync(e1));
            Assert.False(await store.EnqueueEventAsync(e1)); // Deduplicated locally
            Assert.True(await store.EnqueueEventAsync(e2));
            Assert.Equal(2, await store.GetPendingCountAsync());

            var batch = await store.DequeuePendingBatchAsync(10);
            Assert.Equal(2, batch.Count);
            Assert.Equal("evt-1", batch[0].EventId);
            Assert.Equal("evt-2", batch[1].EventId);

            // Schedule retry -> pushes next_retry_utc into future
            await store.ScheduleRetryAsync(new[] { batch[0] }, "network down");
            var retryBatch = await store.DequeuePendingBatchAsync(10);
            Assert.Single(retryBatch);
            Assert.Equal("evt-2", retryBatch[0].EventId);

            await store.MarkDeliveredAsync(new[] { "evt-2" });
            Assert.Equal(1, await store.GetPendingCountAsync());
        }
        finally
        {
            Microsoft.Data.Sqlite.SqliteConnection.ClearAllPools();
            if (Directory.Exists(tempDir)) Directory.Delete(tempDir, true);
        }
    }

    [Fact]
    public async Task FileActivityCollector_Detects_Real_File_With_Metadata_Only()
    {
        var watchDir = Path.Combine(Path.GetTempPath(), $"dm_watch_{Guid.NewGuid():N}");
        Directory.CreateDirectory(watchDir);
        var captured = new List<TelemetryEventDto>();
        var tcs = new TaskCompletionSource<bool>();

        try
        {
            using var collector = new FileActivityCollector(
                evt =>
                {
                    lock (captured)
                    {
                        captured.Add(evt);
                        tcs.TrySetResult(true);
                    }
                    return Task.CompletedTask;
                },
                () => "test_user",
                NullLogger<FileActivityCollector>.Instance
            );

            collector.Start(new[] { watchDir });
            Assert.Equal("running", collector.State);

            var testFile = Path.Combine(watchDir, "quarterly_summary.txt");
            await File.WriteAllTextAsync(testFile, "CONFIDENTIAL-CONTENT-MUST-NOT-BE-SENT");

            await Task.WhenAny(tcs.Task, Task.Delay(4000));
            Assert.NotEmpty(captured);

            var first = captured[0];
            Assert.Equal("file_activity", first.EventCategory);
            Assert.Equal("quarterly_summary.txt", first.FileName);
            Assert.Equal(testFile, first.FilePath);
            Assert.NotNull(first.FileHash);
            Assert.True(first.Bytes > 0);
            // Data minimization: serialized event contains metadata, never file contents
            var json = JsonSerializer.Serialize(first);
            Assert.DoesNotContain("CONFIDENTIAL-CONTENT-MUST-NOT-BE-SENT", json);
        }
        finally
        {
            if (Directory.Exists(watchDir)) Directory.Delete(watchDir, true);
        }
    }

    [Fact]
    public async Task NamedPipeIpc_Rejects_Disallowed_Commands_And_Handles_Sync_And_Revocation()
    {
        var tempDir = Path.Combine(Path.GetTempPath(), $"dm_ipc_{Guid.NewGuid():N}");
        Directory.CreateDirectory(tempDir);
        var pipeName = $"DarkMatterTestPipe_{Guid.NewGuid():N}";
        int callStep = 0;

        var handler = new StubHttpHandler(req =>
        {
            var path = req.RequestUri!.AbsolutePath;
            if (path.EndsWith("/enroll"))
            {
                return new HttpResponseMessage(HttpStatusCode.Created)
                {
                    Content = new StringContent(JsonSerializer.Serialize(new
                    {
                        endpoint_id = "EP-TEST01",
                        endpoint_credential = "dkm_ep_test_cred_xyz",
                        org_id = "ORG-DEFAULT",
                        org_name = "DARKMATTER Enterprise",
                        enrolled_user = "alice",
                        status = "active",
                        policy_bundle = new { bundle_version = 1, policies = Array.Empty<object>() }
                    }), Encoding.UTF8, "application/json")
                };
            }
            if (path.EndsWith("/heartbeat"))
            {
                callStep++;
                if (callStep >= 2)
                {
                    return new HttpResponseMessage(HttpStatusCode.Forbidden)
                    {
                        Content = new StringContent("{\"detail\":\"Endpoint has been revoked.\"}", Encoding.UTF8, "application/json")
                    };
                }
                return new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent("{\"endpoint_id\":\"EP-TEST01\",\"status\":\"active\",\"monitoring_enabled\":true,\"policy_bundle_version\":1}", Encoding.UTF8, "application/json")
                };
            }
            if (path.EndsWith("/telemetry"))
            {
                return new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent("{\"batch_id\":\"B1\",\"accepted\":1,\"duplicates_skipped\":0,\"rejected\":0,\"results\":[{\"event_id\":\"evt-sync-1\",\"status\":\"accepted\"}]}", Encoding.UTF8, "application/json")
                };
            }
            return new HttpResponseMessage(HttpStatusCode.NotFound);
        });

        try
        {
            using var store = new LocalTelemetryStore(Path.Combine(tempDir, "agent.db"), DataProtectionScope.CurrentUser);
            using var api = new ServerApiClient(handler);
            using var coordinator = new AgentCoordinator(store, api, NullLoggerFactory.Instance);
            await coordinator.InitializeAsync();

            var ipcServer = new NamedPipeIpcServer(coordinator, NullLogger<NamedPipeIpcServer>.Instance, pipeName);
            using var cts = new CancellationTokenSource();
            var serverTask = ipcServer.RunAsync(cts.Token);

            async Task<IpcResponse> CallPipeAsync(IpcRequest req)
            {
                using var client = new NamedPipeClientStream(".", pipeName, PipeDirection.InOut, PipeOptions.Asynchronous);
                await client.ConnectAsync(3000);
                var payload = Encoding.UTF8.GetBytes(JsonSerializer.Serialize(req) + "\n");
                await client.WriteAsync(payload);
                await client.FlushAsync();
                using var reader = new StreamReader(client, Encoding.UTF8);
                var line = await reader.ReadLineAsync();
                return JsonSerializer.Deserialize<IpcResponse>(line!)!;
            }

            // Disallowed command must be rejected
            var badResp = await CallPipeAsync(new IpcRequest { Command = "DisableMonitoring" });
            Assert.False(badResp.Ok);
            Assert.Contains("not permitted", badResp.Error);

            // Enroll over IPC
            var enrResp = await CallPipeAsync(new IpcRequest
            {
                Command = IpcCommands.Enroll,
                ServerUrl = "https://192.168.1.10:8443",
                EnrollmentToken = "dkm_enr_1234567890",
                Username = "alice",
                Password = "StrongPassword123!"
            });
            Assert.True(enrResp.Ok);
            Assert.Equal("EP-TEST01", enrResp.Status!.EndpointId);
            Assert.Equal("active", enrResp.Status.EndpointStatus);

            // Queue telemetry event and sync
            await coordinator.EnqueueEventForTestAsync(new TelemetryEventDto
            {
                EventId = "evt-sync-1",
                Timestamp = "2026-12-20T10:15:00Z",
                EventCategory = "file_activity",
                Action = "create",
                FileName = "report.pdf",
                CollectionSource = "DarkMatter.FileActivityCollector"
            });

            var syncResp = await CallPipeAsync(new IpcRequest { Command = IpcCommands.TriggerSync });
            Assert.True(syncResp.Ok);
            Assert.Equal(0, syncResp.Status!.QueueDepth);

            // Next heartbeat returns 403 -> endpoint marks itself revoked and stops collectors
            var revResp = await CallPipeAsync(new IpcRequest { Command = IpcCommands.TriggerSync });
            Assert.False(revResp.Ok);
            Assert.Equal("revoked", revResp.Status!.EndpointStatus);
            Assert.Equal("disabled", revResp.Status.MonitoringStatus);

            cts.Cancel();
            await serverTask;
        }
        finally
        {
            Microsoft.Data.Sqlite.SqliteConnection.ClearAllPools();
            if (Directory.Exists(tempDir)) Directory.Delete(tempDir, true);
        }
    }
}
