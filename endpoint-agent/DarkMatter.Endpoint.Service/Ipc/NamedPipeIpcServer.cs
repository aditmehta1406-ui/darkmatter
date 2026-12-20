using System.IO.Pipes;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Text.Json;
using DarkMatter.Endpoint.Shared;
using Microsoft.Extensions.Logging;

namespace DarkMatter.Endpoint.Service.Ipc;

public sealed class NamedPipeIpcServer
{
    private readonly AgentCoordinator _coordinator;
    private readonly ILogger<NamedPipeIpcServer> _logger;
    private readonly string _pipeName;

    public NamedPipeIpcServer(
        AgentCoordinator coordinator,
        ILogger<NamedPipeIpcServer> logger,
        string pipeName = IpcConstants.PipeName)
    {
        _coordinator = coordinator;
        _logger = logger;
        _pipeName = pipeName;
    }

    private static PipeSecurity BuildRestrictedPipeSecurity()
    {
        var sec = new PipeSecurity();
        sec.AddAccessRule(new PipeAccessRule(
            new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null),
            PipeAccessRights.FullControl,
            AccessControlType.Allow));
        sec.AddAccessRule(new PipeAccessRule(
            new SecurityIdentifier(WellKnownSidType.BuiltinAdministratorsSid, null),
            PipeAccessRights.FullControl,
            AccessControlType.Allow));
        // Authenticated local desktop users can connect via allowlisted IPC commands only
        sec.AddAccessRule(new PipeAccessRule(
            new SecurityIdentifier(WellKnownSidType.AuthenticatedUserSid, null),
            PipeAccessRights.ReadWrite,
            AccessControlType.Allow));
        return sec;
    }

    public async Task RunAsync(CancellationToken ct)
    {
        _logger.LogInformation("Starting NamedPipeIpcServer on \\\\.\\pipe\\{PipeName}", _pipeName);
        var pipeSecurity = BuildRestrictedPipeSecurity();

        while (!ct.IsCancellationRequested)
        {
            NamedPipeServerStream? server = null;
            try
            {
                server = NamedPipeServerStreamAcl.Create(
                    _pipeName,
                    PipeDirection.InOut,
                    NamedPipeServerStream.MaxAllowedServerInstances,
                    PipeTransmissionMode.Byte,
                    PipeOptions.Asynchronous,
                    4096,
                    4096,
                    pipeSecurity
                );

                await server.WaitForConnectionAsync(ct).ConfigureAwait(false);
                var connectedPipe = server;
                server = null;
                _ = Task.Run(() => HandleClientAsync(connectedPipe, ct), ct);
            }
            catch (OperationCanceledException)
            {
                server?.Dispose();
                break;
            }
            catch (Exception ex) when (!ct.IsCancellationRequested)
            {
                server?.Dispose();
                _logger.LogError(ex, "NamedPipeIpcServer accept loop error");
                try { await Task.Delay(500, ct).ConfigureAwait(false); } catch (OperationCanceledException) { break; }
            }
            catch (Exception)
            {
                server?.Dispose();
                break;
            }
        }
    }

    private async Task HandleClientAsync(NamedPipeServerStream pipe, CancellationToken ct)
    {
        await using (pipe)
        {
            IpcResponse response;
            try
            {
                using var reader = new StreamReader(pipe, Encoding.UTF8, detectEncodingFromByteOrderMarks: false, bufferSize: 4096, leaveOpen: true);
                var line = await reader.ReadLineAsync(ct).ConfigureAwait(false);
                if (string.IsNullOrWhiteSpace(line) || Encoding.UTF8.GetByteCount(line) > IpcConstants.MaxMessageBytes)
                {
                    response = new IpcResponse { Ok = false, Error = "Invalid or oversized IPC payload." };
                }
                else
                {
                    var req = JsonSerializer.Deserialize<IpcRequest>(line);
                    if (req == null || string.IsNullOrWhiteSpace(req.Command))
                    {
                        response = new IpcResponse { Ok = false, Error = "Malformed IPC request." };
                    }
                    else
                    {
                        response = await _coordinator.HandleIpcAsync(req, ct).ConfigureAwait(false);
                    }
                }
            }
            catch (Exception ex)
            {
                response = new IpcResponse { Ok = false, Error = $"IPC processing error: {ex.Message}" };
            }

            var outJson = JsonSerializer.Serialize(response) + "\n";
            var outBytes = Encoding.UTF8.GetBytes(outJson);
            await pipe.WriteAsync(outBytes, ct).ConfigureAwait(false);
            await pipe.FlushAsync(ct).ConfigureAwait(false);
        }
    }
}
