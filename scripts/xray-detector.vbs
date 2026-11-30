' Startar X-ray detector utan konsolfonster (TASK-204).
'
' Genvägen på skrivbordet pekar hit, men startlogiken ligger i
' xray-detector.cmd så att den följer med repot. Den här filen behöver bara
' ta reda på var den själv ligger.
'
' Fönsterstilen 0 ger en dold konsol, inte ingen konsol: appen skriver
' Qt-meddelanden och kraschdialoger till stderr, och de kräver en giltig
' stderr. Med en dold konsol hamnar de i loggen i stället för att tappas.

Option Explicit

Dim skal, fil, rot, start, kod

Set skal = CreateObject("WScript.Shell")
Set fil = CreateObject("Scripting.FileSystemObject")

rot = fil.GetParentFolderName(fil.GetParentFolderName(WScript.ScriptFullName))
start = fil.BuildPath(rot, "scripts\xray-detector.cmd")
skal.CurrentDirectory = rot

' True = vänta på cmd.exe, så att slutkoden kan kontrolleras.
kod = skal.Run("cmd.exe /c """ & start & """", 0, True)

If kod <> 0 Then
    MsgBox "X-ray detector avslutades med felkod " & kod & "." & vbCrLf & vbCrLf & _
           "Se loggarna i " & fil.BuildPath(rot, "logs") & ".", _
           vbExclamation, "X-ray detector"
End If
