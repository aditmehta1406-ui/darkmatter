using System.IO;
using System.IO.Pipes;
using System.Text;
using System.Text.Json;
using DarkMatter.Endpoint.Shared;

namespace DarkMatter.Endpoint.Desktop;

public sealed class NamedPipeIpcClient
{
    private readonly string _pipeName;

    public NamedPipeIpcClient(string pipeName = IpcConstants.PipeName)
    {
        _pipeName = pipeName;
    }

    public async Task<IpcResponse> SendAsync(IpcRequest request, CancellationToken ct = default)
    {
        using var client = new NamedPipeClientStream(".", _pipeName, PipeDirection.InOut, PipeOptions.Asynchronous);
        await client.ConnectAsync(2500, ct).ConfigureAwait(false);

        var json = JsonSerializer.Serialize(request) + "\n";
        var bytes = Encoding.UTF8.GetBytes(json);
        await client.WriteAsync(bytes, ct).ConfigureAwait(false);
        await client.FlushAsync(ct).ConfigureAwait(false);

        using var reader = new StreamReader(client, Encoding.UTF8, detectEncodingFromByteOrderMarks: false, bufferSize: 4096, leaveOpen: true);
        var line = await reader.ReadLineAsync(ct).ConfigureAwait(false);
        if (string.IsNullOrWhiteSpace(line))
            return new IpcResponse { Ok = false, Error = "No response received from DARKMATTER background service." };

        return JsonSerializer.Deserialize<IpcResponse>(line)
               ?? new IpcResponse { Ok = false, Error = "Invalid IPC response format." };
    }
}
