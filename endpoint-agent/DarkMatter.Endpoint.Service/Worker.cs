using DarkMatter.Endpoint.Service.Ipc;
using DarkMatter.Endpoint.Service.Storage;

namespace DarkMatter.Endpoint.Service;

public sealed class Worker : BackgroundService
{
    private readonly AgentCoordinator _coordinator;
    private readonly NamedPipeIpcServer _ipcServer;
    private readonly LocalTelemetryStore _store;
    private readonly ILogger<Worker> _logger;

    public Worker(
        AgentCoordinator coordinator,
        NamedPipeIpcServer ipcServer,
        LocalTelemetryStore store,
        ILogger<Worker> logger)
    {
        _coordinator = coordinator;
        _ipcServer = ipcServer;
        _store = store;
        _logger = logger;
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        _logger.LogInformation("DARKMATTER Endpoint Service initializing...");
        await _coordinator.InitializeAsync(stoppingToken);

        var ipcTask = _ipcServer.RunAsync(stoppingToken);
        var lastPrune = DateTime.UtcNow;

        while (!stoppingToken.IsCancellationRequested)
        {
            await _coordinator.RunSyncAndHeartbeatCycleAsync(stoppingToken);
            if ((DateTime.UtcNow - lastPrune).TotalHours >= 6)
            {
                await _store.PruneDeliveredOlderThanAsync(7, stoppingToken);
                lastPrune = DateTime.UtcNow;
            }
            try
            {
                await Task.Delay(TimeSpan.FromSeconds(15), stoppingToken);
            }
            catch (OperationCanceledException)
            {
                break;
            }
        }

        await ipcTask;
        _logger.LogInformation("DARKMATTER Endpoint Service stopped cleanly.");
    }
}
