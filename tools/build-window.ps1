$ErrorActionPreference = 'Stop'
$fx = "$env:windir\Microsoft.NET\Framework64\v4.0.30319"
$refs = "${env:ProgramFiles(x86)}\Windows Kits\10\References"
$meta = Get-ChildItem "$refs\*\Windows.Foundation.UniversalApiContract\*\*.winmd" | Sort-Object FullName | Select-Object -Last 1
$base = Get-ChildItem "$refs\*\Windows.Foundation.FoundationContract\*\*.winmd" | Sort-Object FullName | Select-Object -Last 1
$lib = "${env:ProgramFiles(x86)}\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.8"
if (!$meta) { throw 'Windows SDK required' }
$rt = Get-ChildItem "$env:windir\Microsoft.NET\assembly\GAC_MSIL\System.Runtime.WindowsRuntime\*\System.Runtime.WindowsRuntime.dll" | Select-Object -First 1
if (!$rt) { throw 'Windows Runtime library missing' }
& "$fx\csc.exe" /nologo /codepage:65001 /optimize+ /out:ihg-window.exe /r:System.Drawing.dll /r:System.Web.Extensions.dll "/r:$($meta.FullName)" "/r:$($base.FullName)" "/r:$lib\Facades\System.Runtime.dll" "/r:$lib\Facades\System.Runtime.InteropServices.WindowsRuntime.dll" "/r:$($rt.FullName)" tools\Window.cs
if ($LASTEXITCODE) { throw 'Window helper compile failed' }
