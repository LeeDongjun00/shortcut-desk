Action_jenkins()
{
    Hotstring("Reset")

    OpenBrowser(Site("jenkins"), "origin")
}

Action_dev()
{
    Hotstring("Reset")

    OpenBrowser(Site("dev"), "origin")
}

Action_portal()
{
    Hotstring("Reset")

    OpenBrowser(Site("portal"), "origin")
}

Action_mobile()
{
    Hotstring("Reset")
    OpenBrowser(Site("mobile"), "mobile", true)
}

OpenMobileChrome(url)
{
    global targetMonitor
    global mobileWidth
    global mobileHeight

    oldWindows := Map()

    for hwnd in WinGetList("ahk_exe chrome.exe")
        oldWindows[hwnd] := true

    Run 'chrome.exe --new-window "' url '"'

    newHwnd := 0

    Loop 40 {

        Sleep 100

        for hwnd in WinGetList("ahk_exe chrome.exe") {

            if !oldWindows.Has(hwnd) {

                newHwnd := hwnd
                break
            }
        }

        if newHwnd
            break
    }

    if !newHwnd {

        MsgBox "새 Chrome 창을 찾지 못했습니다."
        return
    }

    MonitorGetWorkArea(
        targetMonitor,
        &left,
        &top,
        &right,
        &bottom
    )

    x := left + ((right - left - mobileWidth) / 2)
    y := top + ((bottom - top - mobileHeight) / 2)

    try {

        WinRestore("ahk_id " newHwnd)

        Sleep 100

        WinMove(
            x,
            y,
            mobileWidth,
            mobileHeight,
            "ahk_id " newHwnd
        )

        WinActivate("ahk_id " newHwnd)
    }
}

Action_chrome_close()
{
    Hotstring("Reset")

    if WinActive("ahk_exe chrome.exe")
        WinClose("A")
}

Action_kakao_open()
{
    OpenKakaoMain()
}

Action_kakao_minimize()
{
    MinimizeKakaoMain()
}

Action_window_info()
{
    try {
        WinGetPos(&x, &y, &width, &height, "A")
        title := WinGetTitle("A")

        MsgBox(
            "창 제목: " title
            . "`nX: " x
            . "`nY: " y
            . "`n가로: " width
            . "`n세로: " height,
            "현재 창 정보"
        )
    } catch {
        MsgBox "활성 창의 정보를 가져오지 못했습니다."
    }
}

Action_kakao_close_chats()
{
    for hwnd in WinGetList("ahk_exe KakaoTalk.exe") {
        try {
            title := WinGetTitle("ahk_id " hwnd)
            if (title != "" && title != "카카오톡")
                WinClose("ahk_id " hwnd)
        }
    }
}

Action_kakao_chat_tab()
{
    ClickKakaoTab(110, 55)
}

Action_kakao_open_tab()
{
    ClickKakaoTab(182, 55)
}

Action_kakao_scroll_up()
{
    ScrollKakaoList("Up")
}

Action_kakao_scroll_down()
{
    ScrollKakaoList("Down")
}

Action_kakao_launch()
{
    if ProcessExist("KakaoTalk.exe") {

        ToolTip "이미 실행 중"
        SetTimer HideToolTip, -1000

        return
    }

    localAppData := EnvGet("LOCALAPPDATA")

    paths := [
        "C:\Program Files\Kakao\KakaoTalk\KakaoTalk.exe",
        "C:\Program Files (x86)\Kakao\KakaoTalk\KakaoTalk.exe",
        localAppData "\Kakao\KakaoTalk\KakaoTalk.exe"
    ]

    for path in paths {

        if FileExist(path) {

            Run path

            ToolTip "실행"
            SetTimer HideToolTip, -1000

            Loop 60 {

                Sleep 250

                for hwnd in WinGetList("ahk_exe KakaoTalk.exe") {
                    try WinMinimize("ahk_id " hwnd)
                }
            }

            return
        }
    }

    ToolTip "실행 실패"
    SetTimer HideToolTip, -2000
}

Action_kakao_exit()
{
    if ProcessExist("KakaoTalk.exe")
        ProcessClose "KakaoTalk.exe"
}

Action_kakao_position()
{
    global seenChats

    if (MonitorGetCount() >= 3) {
        x := -556
        y := 1141
        width := 389
        height := 577
    } else {
        MonitorGetWorkArea(
            1,
            &left,
            &top,
            &right,
            &bottom
        )

        width := 380
        height := 500

        x := right - width
        y := bottom - height
    }

    current := Map()

    for hwnd in WinGetList("ahk_exe KakaoTalk.exe") {

        try {
            title := WinGetTitle("ahk_id " hwnd)
        }
        catch {
            continue
        }

        if (title = "" || title = "카카오톡")
            continue

        current[hwnd] := true

        if !seenChats.Has(hwnd) {

            try WinMove(
                x,
                y,
                width,
                height,
                "ahk_id " hwnd
            )

            seenChats[hwnd] := true
        }
    }

    for hwnd, _ in seenChats.Clone() {

        if !current.Has(hwnd)
            seenChats.Delete(hwnd)
    }
}

Action_overlay()
{
    global overlayHwnd
    hwnd := WinExist("A")

    if !hwnd
        return

    WinMove(
        0,
        599,
        569,
        436,
        "ahk_id " hwnd
    )

    WinSetAlwaysOnTop(
        1,
        "ahk_id " hwnd
    )

    WinSetTransparent(
        38,
        "ahk_id " hwnd
    )
    overlayHwnd := hwnd
}

Action_restore()
{
    hwnd := WinExist("A")

    if !hwnd
        return

    WinSetAlwaysOnTop(
        0,
        "ahk_id " hwnd
    )

    WinSetTransparent(
        255,
        "ahk_id " hwnd
    )
}

Action_overlay_hidden()
{
    global overlayHwnd

    hwnd := WinExist("A")

    if !hwnd
        return

    WinMove(
        0,
        599,
        569,
        436,
        "ahk_id " hwnd
    )

    WinSetAlwaysOnTop(
        1,
        "ahk_id " hwnd
    )

    WinSetTransparent(
        0,
        "ahk_id " hwnd
    )

    overlayHwnd := hwnd
}

Action_overlay_close()
{
    global overlayHwnd

    if (overlayHwnd && WinExist("ahk_id " overlayHwnd)) {

        WinClose("ahk_id " overlayHwnd)

        overlayHwnd := 0
        return
    }
}

Action_codex()
{
    codexWin := "ChatGPT ahk_exe ChatGPT.exe"
    if !WinExist(codexWin)
        codexWin := "ChatGPT ahk_exe Codex.exe"

    if WinExist(codexWin) {

        WinRestore(codexWin)

        WinMove(
            24,
            228,
            608,
            806,
            codexWin
        )

        WinSetAlwaysOnTop(1, codexWin)

        WinActivate(codexWin)
    }
}

HideToolTip()
{
    ToolTip()
}

GetKakaoMainHwnd()
{
    for hwnd in WinGetList("ahk_exe KakaoTalk.exe") {
        try {
            if (WinGetTitle("ahk_id " hwnd) = "카카오톡")
                return hwnd
        }
    }

    return 0
}

OpenKakaoMain()
{
    mainHwnd := GetKakaoMainHwnd()

    if mainHwnd {
        try WinShow("ahk_id " mainHwnd)
        try WinRestore("ahk_id " mainHwnd)
        try WinActivate("ahk_id " mainHwnd)
    }
}

MinimizeKakaoMain()
{
    mainHwnd := GetKakaoMainHwnd()

    if mainHwnd {
        try WinMinimize("ahk_id " mainHwnd)
    }
}

ClickKakaoTab(x, y)
{
    mainHwnd := GetKakaoMainHwnd()

    if !mainHwnd {
        MsgBox "카카오톡 메인창을 찾지 못했습니다."
        return
    }

    try WinShow("ahk_id " mainHwnd)
    try WinRestore("ahk_id " mainHwnd)

    Sleep 150

    try ControlClick(
        "x" x " y" y,
        "ahk_id " mainHwnd,
        ,
        "Left",
        1,
        "NA"
    )
}

ScrollKakaoList(direction)
{
    mainHwnd := GetKakaoMainHwnd()

    if !mainHwnd
        return

    x := 150
    y := 300

    if (direction = "Up") {

        try ControlClick(
            "x" x " y" y,
            "ahk_id " mainHwnd,
            ,
            "WheelUp",
            2,
            "NA"
        )

    } else {

        try ControlClick(
            "x" x " y" y,
            "ahk_id " mainHwnd,
            ,
            "WheelDown",
            2,
            "NA"
        )
    }
}

OpenNewChromeTab(url)
{
    for hwnd in WinGetList("ahk_exe chrome.exe") {

        try {

            WinGetPos(
                &x,
                &y,
                &w,
                &h,
                "ahk_id " hwnd
            )

            if (w >= 700) {

                WinActivate("ahk_id " hwnd)
                if !WinWaitActive("ahk_id " hwnd, , 1)
                    continue

                Send "^t"

                Sleep 100
                if !WinActive("ahk_id " hwnd)
                    break

                Send "^l"
                SendText url
                Send "{Enter}"

                return
            }
        }
    }

    Run 'chrome.exe --new-window "' url '"'

    Sleep 700

    if WinActive("ahk_exe chrome.exe")
        try WinMaximize("A")
}
