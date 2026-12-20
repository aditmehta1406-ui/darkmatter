using DarkMatter.Endpoint.Service;
using DarkMatter.Endpoint.Service.Ipc;
using DarkMatter.Endpoint.Service.Storage;
using DarkMatter.Endpoint.Service.Sync;

var builder = Host.CreateApplicationBuilder(args);
builder.Services.AddWindowsService(options =>
{
    options.ServiceName = "DarkMatterEndpointService";
});

builder.Services.AddSingleton<LocalTelemetryStore>();
builder.Services.AddSingleton<ServerApiClient>();
builder.Services.AddSingleton<AgentCoordinator>();
builder.Services.AddSingleton<NamedPipeIpcServer>();
builder.Services.AddHostedService<Worker>();

var host = builder.Build();
host.Run();
