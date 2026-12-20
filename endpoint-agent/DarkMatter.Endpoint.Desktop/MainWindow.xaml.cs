using System.Windows;
using System.Windows.Media;
using DarkMatter.Endpoint.Shared;

namespace DarkMatter.Endpoint.Desktop;

public partial class MainWindow : Window
{
    private readonly NamedPipeIpcClient _ipc = new();
    private readonly System.Windows.Threading.DispatcherTimer _timer = new();

    public MainWindow()
    {
        InitializeComponent();
        _timer.Interval = TimeSpan.FromSeconds(10);
        _timer.Tick += async (_, _) => await RefreshStatusAsync();
        Loaded += async (_, _) =>
        {
            await RefreshStatusAsync();
            _timer.Start();
        };
    }

    private async Task RefreshStatusAsync()
    {
        try
        {
            var resp = await _ipc.SendAsync(new IpcRequest
            {
                Command = IpcCommands.GetStatus,
                CallerUser = Environment.UserName
            });
            if (!resp.Ok || resp.Status == null)
            {
                ShowUnavailableBanner(resp.Error ?? "Unknown IPC error from background service.");
                return;
            }
            RenderStatus(resp.Status);
        }
        catch (Exception ex)
        {
            ShowUnavailableBanner($"Cannot reach DARKMATTER Windows Service (\\\\.\\pipe\\{IpcConstants.PipeName}): {ex.Message}");
        }
    }

    private void ShowUnavailableBanner(string detail)
    {
        BannerAlert.Visibility = Visibility.Visible;
        TxtAlertTitle.Text = "Monitoring Unavailable — Background Service Unreachable";
        TxtAlertBody.Text = detail + " Ensure 'DarkMatterEndpointService' is installed and running.";
        TxtStatusBadge.Text = "UNAVAILABLE";
        BadgeStatus.Background = new SolidColorBrush(Color.FromRgb(153, 27, 27));
    }

    private void RenderStatus(EndpointStatusDto st)
    {
        if (st.EndpointStatus == "revoked")
        {
            BannerAlert.Visibility = Visibility.Visible;
            TxtAlertTitle.Text = "Endpoint Revoked by Administrator";
            TxtAlertBody.Text = "This device's enrollment was revoked. Telemetry collection and synchronization are disabled.";
            BadgeStatus.Background = new SolidColorBrush(Color.FromRgb(153, 27, 27));
        }
        else if (st.EndpointStatus == "disabled")
        {
            BannerAlert.Visibility = Visibility.Visible;
            TxtAlertTitle.Text = "Monitoring Paused by Administrator";
            TxtAlertBody.Text = "Your administrator has temporarily disabled monitoring on this endpoint.";
            BadgeStatus.Background = new SolidColorBrush(Color.FromRgb(146, 64, 14));
        }
        else if (!st.IsEnrolled)
        {
            BannerAlert.Visibility = Visibility.Visible;
            TxtAlertTitle.Text = "Endpoint Not Enrolled";
            TxtAlertBody.Text = "Monitoring is inactive until you configure your local DARKMATTER server URL and authenticate with an enrollment token below.";
            BadgeStatus.Background = new SolidColorBrush(Color.FromRgb(71, 85, 105));
        }
        else if (st.SyncStatus == "offline" || st.MonitoringStatus != "healthy")
        {
            BannerAlert.Visibility = Visibility.Visible;
            TxtAlertTitle.Text = $"Attention: Monitoring={st.MonitoringStatus}, Sync={st.SyncStatus}";
            TxtAlertBody.Text = st.LastError ?? "Server temporarily unreachable; telemetry events are safely queued locally and will synchronize automatically.";
            BadgeStatus.Background = new SolidColorBrush(Color.FromRgb(180, 83, 9));
        }
        else
        {
            BannerAlert.Visibility = Visibility.Collapsed;
            BadgeStatus.Background = new SolidColorBrush(Color.FromRgb(21, 128, 61));
        }

        TxtStatusBadge.Text = st.EndpointStatus.ToUpperInvariant();
        TxtEndpointId.Text = $"Endpoint ID: {(string.IsNullOrEmpty(st.EndpointId) ? "Not Enrolled" : st.EndpointId)}";
        TxtOrgName.Text = $"Organization: {(string.IsNullOrEmpty(st.OrgName) ? "—" : $"{st.OrgName} ({st.OrgId})")}";
        TxtEnrolledUser.Text = $"Authenticated User: {(string.IsNullOrEmpty(st.EnrolledUser) ? Environment.UserName : st.EnrolledUser)}";
        TxtDeviceInfo.Text = $"Device / OS: {st.DeviceName} | {st.OsVersion}";
        TxtAgentVersion.Text = $"Agent Version: {st.AgentVersion}";

        TxtMonitoringHealth.Text = $"Monitoring Health: {st.MonitoringStatus}";
        TxtSyncHealth.Text = $"Synchronization Health: {st.SyncStatus}";
        TxtQueueDepth.Text = $"Local Event Queue: {st.QueueDepth} pending";
        TxtLastSync.Text = $"Last Sync (UTC): {st.LastSyncUtc ?? "Never"}";
        TxtCollectors.Text = "Collectors: " + string.Join(", ", st.CollectorStates.Select(kv => $"{kv.Key}={kv.Value}"));

        if (!string.IsNullOrWhiteSpace(st.ServerUrl) && string.IsNullOrWhiteSpace(TxtServerUrl.Text))
            TxtServerUrl.Text = st.ServerUrl;
        if (!string.IsNullOrWhiteSpace(st.TrustedThumbprint) && string.IsNullOrWhiteSpace(TxtThumbprint.Text))
            TxtThumbprint.Text = st.TrustedThumbprint;

        TxtPrivacyNotice.Text = st.DataMinimizationNotice;
        TxtMonitoredFolders.Text = "Monitored Folders: " + (st.MonitoredFolders.Count > 0 ? string.Join(" | ", st.MonitoredFolders) : "None active");
        TxtPoliciesList.Text = st.ActivePolicies.Count > 0
            ? "Active Organizational Policies (Read-Only): " + string.Join(" • ", st.ActivePolicies.Select(p => $"{p.PolicyId} v{p.Version} ({p.Name})"))
            : "Active Organizational Policies: None synchronized yet.";
    }

    private void SetFeedback(string message, bool isError = false)
    {
        TxtActionFeedback.Foreground = new SolidColorBrush(isError ? Color.FromRgb(248, 113, 113) : Color.FromRgb(52, 211, 153));
        TxtActionFeedback.Text = message;
    }

    private async void BtnRefresh_Click(object sender, RoutedEventArgs e) => await RefreshStatusAsync();

    private async void BtnSyncNow_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            var resp = await _ipc.SendAsync(new IpcRequest { Command = IpcCommands.TriggerSync, CallerUser = Environment.UserName });
            SetFeedback(resp.Ok ? "Synchronization and heartbeat completed." : (resp.Error ?? "Sync failed."), !resp.Ok);
            if (resp.Status != null) RenderStatus(resp.Status);
        }
        catch (Exception ex) { SetFeedback(ex.Message, true); }
    }

    private async void BtnReconnect_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            var resp = await _ipc.SendAsync(new IpcRequest
            {
                Command = IpcCommands.Reconnect,
                ServerUrl = TxtServerUrl.Text,
                AllowInsecureDevHttp = ChkDevHttp.IsChecked == true,
                CallerUser = Environment.UserName,
            });
            SetFeedback(resp.Ok ? "Reconnected to DARKMATTER server." : (resp.Error ?? "Reconnect failed."), !resp.Ok);
            if (resp.Status != null) RenderStatus(resp.Status);
        }
        catch (Exception ex) { SetFeedback(ex.Message, true); }
    }

    private async void BtnSaveServer_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            var resp = await _ipc.SendAsync(new IpcRequest
            {
                Command = IpcCommands.ConfigureServer,
                ServerUrl = TxtServerUrl.Text,
                TrustedThumbprint = TxtThumbprint.Text,
                AllowInsecureDevHttp = ChkDevHttp.IsChecked == true,
                CallerUser = Environment.UserName,
            });
            SetFeedback(resp.Ok ? "Server connection settings saved securely by service." : (resp.Error ?? "Configuration rejected."), !resp.Ok);
            if (resp.Status != null) RenderStatus(resp.Status);
        }
        catch (Exception ex) { SetFeedback(ex.Message, true); }
    }

    private async void BtnEnroll_Click(object sender, RoutedEventArgs e)
    {
        try
        {
            BtnEnroll.IsEnabled = false;
            var resp = await _ipc.SendAsync(new IpcRequest
            {
                Command = IpcCommands.Enroll,
                ServerUrl = TxtServerUrl.Text,
                TrustedThumbprint = TxtThumbprint.Text,
                AllowInsecureDevHttp = ChkDevHttp.IsChecked == true,
                EnrollmentToken = TxtEnrollmentToken.Text,
                Username = TxtUsername.Text,
                Password = TxtPassword.Password,
                CallerUser = Environment.UserName,
            });
            TxtPassword.Clear();
            SetFeedback(resp.Ok ? "Endpoint enrolled successfully and monitoring started." : (resp.Error ?? "Enrollment failed."), !resp.Ok);
            if (resp.Status != null) RenderStatus(resp.Status);
        }
        catch (Exception ex)
        {
            SetFeedback(ex.Message, true);
        }
        finally
        {
            BtnEnroll.IsEnabled = true;
        }
    }
}
