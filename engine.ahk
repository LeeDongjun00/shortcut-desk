#Requires AutoHotkey v2.0
#SingleInstance Off
#NoTrayIcon
Persistent

state := A_ScriptDir
owner := Integer(A_Args[1])
node := A_Args[2]
runner := A_Args[3]
browserHelper := A_Args[4]
browserRequest := 0
enabled := Map()
running := Map()
lastPress := Map()
actions := Map()
sites := Map()
opening := Map()
seenChats := Map()
overlayHwnd := 0
targetMonitor := 1
mobileWidth := 430
mobileHeight := 990

ReadEnabled()
WriteHeartbeat()
SetTimer ReadEnabled, 120
SetTimer CheckOwner, 1000
SetTimer WriteHeartbeat, 1500
SetTimer ReadRequests, 75

ReadEnabled() {
    global enabled
    try {
        next := Map()
        for id in StrSplit(FileRead(state "\enabled.txt", "UTF-8"), "`n", "`r") {
            if id != ""
                next[id] := true
        }
        enabled := next
        for id in lastPress.Clone() {
            if !next.Has(id)
                lastPress.Delete(id)
        }
    }
}

CheckOwner() {
    if !ProcessExist(owner)
        ExitApp
}

WriteHeartbeat() {
    try {
        file := FileOpen(state "\heartbeat", "w", "UTF-8-RAW")
        file.Write(A_TickCount)
        file.Close()
    }
}

Site(name) {
    if !sites.Has(name)
        throw Error("data/sites.json에 주소를 설정하세요: " name)
    return sites[name]
}

OpenBrowser(url, mode := "", mobile := false) {
    url := Trim(url, " `t`r`n")
    if !RegExMatch(url, 'i)^https?://[^"\s]+\z')
        throw Error("올바른 http 또는 https 주소가 필요합니다.")
    if opening.Has(url)
        return
    opening[url] := true
    try {
        if !mode
            mode := RegExMatch(url, 'i)^https?://[^/?#]+/?$') ? "origin" : "exact"
        if FocusChromeTab(url, mode)
            return
        if mobile
            OpenMobileChrome(url)
        else
            OpenNewChromeTab(url)
    } finally {
        opening.Delete(url)
    }
}

FocusChromeTab(url, mode) {
    global browserRequest
    browserRequest += 1
    request := state "\chrome-" browserRequest ".txt"
    result := request ".result"
    FileAppend(url "`n" mode, request, "UTF-8-RAW")
    try {
        powershell := A_WinDir "\System32\WindowsPowerShell\v1.0\powershell.exe"
        command := Format('"{1}" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "{2}" "{3}" "{4}"',
            powershell, browserHelper, request, result)
        Run(command, state, "Hide", &pid)
        ProcessWaitClose(pid, 8)
        if ProcessExist(pid) {
            try ProcessClose pid
            ReportError("Chrome", "기존 탭을 찾는 데 시간이 너무 오래 걸렸습니다.")
            return false
        }
        if !FileExist(result) {
            if FileExist(result ".error")
                ReportError("Chrome", FileRead(result ".error", "UTF-8"))
            return false
        }
        hwnd := Integer(FileRead(result))
        if !WinExist("ahk_id " hwnd " ahk_exe chrome.exe")
            return false
        WinActivate("ahk_id " hwnd)
        return true
    } catch as err {
        ReportError("Chrome", err.Message)
        return false
    } finally {
        try FileDelete request
        try FileDelete result
        try FileDelete result ".error"
    }
}

IsOn(id) {
    return enabled.Has(id)
}

DoublePress(id) {
    now := A_TickCount
    previous := lastPress.Get(id, -501)
    if now - previous <= 500 {
        lastPress.Delete(id)
        return true
    }
    lastPress[id] := now
    return false
}

Invoke(id, action := "") {
    if !IsOn(id)
        return
    try {
        if action != "" {
            actions[action].Call()
            return
        }
        if running.Has(id) && ProcessExist(running[id])
            return
        command := Format('"{1}" "{2}" "{3}" "{4}"', node, runner, state, id)
        Run(command, state, "Hide", &pid)
        running[id] := pid
    } catch as err {
        ReportError(id, err.Message)
    }
}

ReportError(id, message) {
    try FileAppend(id ": " message "`n", state "\errors.log", "UTF-8-RAW")
}

ReadRequests() {
    Loop Files state "\request-*.job" {
        request := A_LoopFileFullPath
        try lines := StrSplit(FileRead(request, "UTF-8"), "`n", "`r", 3)
        catch
            continue
        try FileDelete request
        catch
            continue
        result := "ok"
        try {
            if !IsOn(lines[1])
                throw Error("단축키가 꺼져 있습니다.")
            switch lines[2] {
                case "run": actions[lines[3]].Call()
                case "open": OpenBrowser(lines[3])
                case "notify":
                    ToolTip lines[3]
                    SetTimer HideToolTip, -2500
                default: throw Error("지원하지 않는 동작입니다.")
            }
        } catch as err {
            result := err.Message
        }
        try FileAppend(result, request ".tmp", "UTF-8-RAW")
        try FileMove(request ".tmp", request ".result")
    }
}
