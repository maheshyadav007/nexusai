# Windows settings, by PowerShell

Run each with the PowerShell tool. Then check the result (the "Check" line).

## Volume

- Up, down or mute by the volume keys (2% a press; works on any PC):
  - Down to zero, then up to 30%: $k = New-Object -ComObject WScript.Shell; 1..50 | % { $k.SendKeys([char]174) }; 1..15 | % { $k.SendKeys([char]175) }
  - Mute or unmute: (New-Object -ComObject WScript.Shell).SendKeys([char]173)
  - Up 10%: $k = New-Object -ComObject WScript.Shell; 1..5 | % { $k.SendKeys([char]175) }
- To an exact level, or to read it: read volume.ps1 in this skill and run its whole text and, in the same PowerShell command after it, one of: [Audio]::Volume = 0.3 (0 to 1), [Audio]::Volume (reads it), [Audio]::Mute = $true or $false. Each PowerShell call starts fresh, so the two always go together.
- Check: the same with [Audio]::Volume at the end, or open ms-settings:sound.

## Which speaker or headset plays sound

- There's no built-in command for it. Open the Sound page: Start-Process "ms-settings:sound", then Snapshot, find "Choose where to play sound" and pick the device.

## Brightness (laptops and built-in screens)

- Set to 50%: Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=1; Brightness=50}
- Check: (Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness
- An external monitor doesn't take this: say so, and that its own buttons set it.

## Wi-Fi

- What it's connected to: netsh wlan show interfaces
- Disconnect: netsh wlan disconnect. Connect to a known network: netsh wlan connect name="NetworkName"
- Turning the Wi-Fi adapter off needs an administrator: open Start-Process "ms-settings:network-wifi" and use its switch instead.

## Opening a Settings page directly

Start-Process "ms-settings:PAGE", with PAGE one of: sound, apps-volume (volume per app), display, nightlight, bluetooth, network-wifi, notifications, defaultapps, powersleep, mousetouchpad, dateandtime, regionlanguage, windowsupdate. Then Snapshot and use the page.
