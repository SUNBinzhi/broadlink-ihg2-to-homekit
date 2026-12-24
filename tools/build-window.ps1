$ErrorActionPreference = 'Stop'
$sdk = "${env:ProgramFiles(x86)}\Windows Kits\10\UnionMetadata"
$meta = Get-ChildItem "$sdk\10.0.*\Windows.winmd" | Sort-Object FullName | Select-Object -Last 1
$lib = "${env:ProgramFiles(x86)}\Reference Assemblies\Microsoft\Framework\.NETFramework\v4.8"
if (!$meta) { throw 'Windows SDK required' }
$rt = Get-ChildItem "$env:windir\Microsoft.NET\assembly\GAC_MSIL\System.Runtime.WindowsRuntime\*\System.Runtime.WindowsRuntime.dll" | Select-Object -First 1
if (!$rt) { throw 'Windows Runtime library missing' }
$csc = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products '*' -find 'MSBuild\Current\Bin\Roslyn\csc.exe' | Select-Object -First 1
if (!$csc) { throw 'Visual Studio Build Tools with C# required' }
Write-Host $meta.FullName
& $csc /nologo /codepage:65001 /optimize+ /out:ihg-window.exe /r:System.Drawing.dll /r:System.Web.Extensions.dll "/r:$($meta.FullName)" "/r:$lib\Facades\System.Runtime.dll" "/r:$lib\Facades\System.Runtime.InteropServices.WindowsRuntime.dll" "/r:$($rt.FullName)" tools\Window.cs
if ($LASTEXITCODE) { throw 'Window helper compile failed' }
