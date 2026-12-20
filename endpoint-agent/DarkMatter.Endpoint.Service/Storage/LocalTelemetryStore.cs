using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using DarkMatter.Endpoint.Shared;
using Microsoft.Data.Sqlite;

namespace DarkMatter.Endpoint.Service.Storage;

public sealed class QueuedEventRow
{
    public long Id { get; init; }
    public string EventId { get; init; } = string.Empty;
    public TelemetryEventDto Event { get; init; } = new();
    public int RetryCount { get; init; }
}

public sealed class LocalTelemetryStore : IDisposable
{
    private readonly string _dbPath;
    private readonly string _connectionString;
    private readonly SemaphoreSlim _lock = new(1, 1);
    private readonly DataProtectionScope _dpapiScope;

    public LocalTelemetryStore(string? dbPath = null, DataProtectionScope dpapiScope = DataProtectionScope.LocalMachine)
    {
        var defaultDir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
            "DARKMATTER",
            "Agent"
        );
        _dbPath = dbPath ?? Path.Combine(defaultDir, "agent.db");
        Directory.CreateDirectory(Path.GetDirectoryName(_dbPath)!);
        _connectionString = $"Data Source={_dbPath};Mode=ReadWriteCreate;Cache=Shared";
        _dpapiScope = dpapiScope;
        InitializeSchema();
    }

    private void InitializeSchema()
    {
        using var conn = new SqliteConnection(_connectionString);
        conn.Open();
        using var cmd = conn.CreateCommand();
        cmd.CommandText = """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS agent_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_utc TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS event_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                created_at_utc TEXT NOT NULL,
                payload_protected TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                retry_count INTEGER NOT NULL DEFAULT 0,
                next_retry_utc TEXT NOT NULL,
                last_error TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_queue_status_id ON event_queue(status, id);
            """;
        cmd.ExecuteNonQuery();
    }

    public async Task SetConfigAsync(string key, string value, bool protectSecret = false, CancellationToken ct = default)
    {
        var stored = protectSecret ? CredentialProtector.Protect(value, _dpapiScope) : value;
        await _lock.WaitAsync(ct);
        try
        {
            await using var conn = new SqliteConnection(_connectionString);
            await conn.OpenAsync(ct);
            await using var cmd = conn.CreateCommand();
            cmd.CommandText = """
                INSERT INTO agent_config (key, value, updated_utc)
                VALUES ($k, $v, $u)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_utc = excluded.updated_utc;
                """;
            cmd.Parameters.AddWithValue("$k", key);
            cmd.Parameters.AddWithValue("$v", stored);
            cmd.Parameters.AddWithValue("$u", DateTime.UtcNow.ToString("O"));
            await cmd.ExecuteNonQueryAsync(ct);
        }
        finally
        {
            _lock.Release();
        }
    }

    public async Task<string?> GetConfigAsync(string key, bool protectedSecret = false, CancellationToken ct = default)
    {
        await _lock.WaitAsync(ct);
        try
        {
            await using var conn = new SqliteConnection(_connectionString);
            await conn.OpenAsync(ct);
            await using var cmd = conn.CreateCommand();
            cmd.CommandText = "SELECT value FROM agent_config WHERE key = $k;";
            cmd.Parameters.AddWithValue("$k", key);
            var raw = await cmd.ExecuteScalarAsync(ct) as string;
            if (string.IsNullOrEmpty(raw))
                return raw;
            return protectedSecret ? CredentialProtector.Unprotect(raw) : raw;
        }
        finally
        {
            _lock.Release();
        }
    }

    public async Task<bool> EnqueueEventAsync(TelemetryEventDto evt, CancellationToken ct = default)
    {
        var json = JsonSerializer.Serialize(evt);
        var protectedPayload = CredentialProtector.Protect(json, _dpapiScope);
        var nowIso = DateTime.UtcNow.ToString("O");

        await _lock.WaitAsync(ct);
        try
        {
            await using var conn = new SqliteConnection(_connectionString);
            await conn.OpenAsync(ct);

            // Enforce bounded queue size (max 25,000 pending events to prevent disk exhaustion)
            await using (var countCmd = conn.CreateCommand())
            {
                countCmd.CommandText = "SELECT COUNT(*) FROM event_queue WHERE status = 'pending';";
                var pending = Convert.ToInt64(await countCmd.ExecuteScalarAsync(ct));
                if (pending >= 25_000)
                {
                    await using var trimCmd = conn.CreateCommand();
                    trimCmd.CommandText = """
                        DELETE FROM event_queue WHERE id IN (
                            SELECT id FROM event_queue WHERE status = 'pending' ORDER BY id ASC LIMIT 500
                        );
                        """;
                    await trimCmd.ExecuteNonQueryAsync(ct);
                }
            }

            await using var cmd = conn.CreateCommand();
            cmd.CommandText = """
                INSERT OR IGNORE INTO event_queue (event_id, created_at_utc, payload_protected, status, retry_count, next_retry_utc)
                VALUES ($eid, $now, $payload, 'pending', 0, $now);
                """;
            cmd.Parameters.AddWithValue("$eid", evt.EventId);
            cmd.Parameters.AddWithValue("$now", nowIso);
            cmd.Parameters.AddWithValue("$payload", protectedPayload);
            var inserted = await cmd.ExecuteNonQueryAsync(ct);
            return inserted > 0;
        }
        finally
        {
            _lock.Release();
        }
    }

    public async Task<List<QueuedEventRow>> DequeuePendingBatchAsync(int maxBatchSize = 50, CancellationToken ct = default)
    {
        var nowIso = DateTime.UtcNow.ToString("O");
        var list = new List<QueuedEventRow>();
        await _lock.WaitAsync(ct);
        try
        {
            await using var conn = new SqliteConnection(_connectionString);
            await conn.OpenAsync(ct);
            await using var cmd = conn.CreateCommand();
            cmd.CommandText = """
                SELECT id, event_id, payload_protected, retry_count
                FROM event_queue
                WHERE status = 'pending' AND next_retry_utc <= $now
                ORDER BY id ASC
                LIMIT $lim;
                """;
            cmd.Parameters.AddWithValue("$now", nowIso);
            cmd.Parameters.AddWithValue("$lim", maxBatchSize);

            await using var reader = await cmd.ExecuteReaderAsync(ct);
            while (await reader.ReadAsync(ct))
            {
                var id = reader.GetInt64(0);
                var eid = reader.GetString(1);
                var enc = reader.GetString(2);
                var retries = reader.GetInt32(3);
                var json = CredentialProtector.Unprotect(enc);
                var dto = JsonSerializer.Deserialize<TelemetryEventDto>(json);
                if (dto != null)
                {
                    list.Add(new QueuedEventRow { Id = id, EventId = eid, Event = dto, RetryCount = retries });
                }
            }
        }
        finally
        {
            _lock.Release();
        }
        return list;
    }

    public async Task MarkDeliveredAsync(IEnumerable<string> eventIds, string finalStatus = "sent", CancellationToken ct = default)
    {
        var ids = eventIds.ToList();
        if (ids.Count == 0) return;

        await _lock.WaitAsync(ct);
        try
        {
            await using var conn = new SqliteConnection(_connectionString);
            await conn.OpenAsync(ct);
            await using var tx = await conn.BeginTransactionAsync(ct);
            foreach (var eid in ids)
            {
                await using var cmd = conn.CreateCommand();
                cmd.Transaction = (SqliteTransaction)tx;
                cmd.CommandText = "UPDATE event_queue SET status = $st WHERE event_id = $eid;";
                cmd.Parameters.AddWithValue("$st", finalStatus);
                cmd.Parameters.AddWithValue("$eid", eid);
                await cmd.ExecuteNonQueryAsync(ct);
            }
            await tx.CommitAsync(ct);
        }
        finally
        {
            _lock.Release();
        }
    }

    public async Task ScheduleRetryAsync(IEnumerable<QueuedEventRow> rows, string errorMessage, CancellationToken ct = default)
    {
        var list = rows.ToList();
        if (list.Count == 0) return;

        await _lock.WaitAsync(ct);
        try
        {
            await using var conn = new SqliteConnection(_connectionString);
            await conn.OpenAsync(ct);
            await using var tx = await conn.BeginTransactionAsync(ct);
            foreach (var row in list)
            {
                var nextRetryCount = row.RetryCount + 1;
                var backoffSeconds = Math.Min(300, (int)Math.Pow(2, Math.Min(8, nextRetryCount)) * 5);
                var nextUtc = DateTime.UtcNow.AddSeconds(backoffSeconds).ToString("O");

                await using var cmd = conn.CreateCommand();
                cmd.Transaction = (SqliteTransaction)tx;
                cmd.CommandText = """
                    UPDATE event_queue
                    SET retry_count = $rc, next_retry_utc = $nr, last_error = $err
                    WHERE id = $id;
                    """;
                cmd.Parameters.AddWithValue("$rc", nextRetryCount);
                cmd.Parameters.AddWithValue("$nr", nextUtc);
                cmd.Parameters.AddWithValue("$err", errorMessage);
                cmd.Parameters.AddWithValue("$id", row.Id);
                await cmd.ExecuteNonQueryAsync(ct);
            }
            await tx.CommitAsync(ct);
        }
        finally
        {
            _lock.Release();
        }
    }

    public async Task<int> GetPendingCountAsync(CancellationToken ct = default)
    {
        await _lock.WaitAsync(ct);
        try
        {
            await using var conn = new SqliteConnection(_connectionString);
            await conn.OpenAsync(ct);
            await using var cmd = conn.CreateCommand();
            cmd.CommandText = "SELECT COUNT(*) FROM event_queue WHERE status = 'pending';";
            return Convert.ToInt32(await cmd.ExecuteScalarAsync(ct));
        }
        finally
        {
            _lock.Release();
        }
    }

    public async Task PruneDeliveredOlderThanAsync(int days = 7, CancellationToken ct = default)
    {
        var cutoff = DateTime.UtcNow.AddDays(-days).ToString("O");
        await _lock.WaitAsync(ct);
        try
        {
            await using var conn = new SqliteConnection(_connectionString);
            await conn.OpenAsync(ct);
            await using var cmd = conn.CreateCommand();
            cmd.CommandText = "DELETE FROM event_queue WHERE status != 'pending' AND created_at_utc < $cut;";
            cmd.Parameters.AddWithValue("$cut", cutoff);
            await cmd.ExecuteNonQueryAsync(ct);
        }
        finally
        {
            _lock.Release();
        }
    }

    public void Dispose()
    {
        _lock.Dispose();
    }
}
