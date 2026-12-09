# Shortcut Desk

Windows 전역 단축키를 목록에서 켜고 끄고, JavaScript로 동작을 등록하는 앱입니다. Chrome에서 같은 사이트나 주소가 이미 열려 있으면 해당 탭으로 전환합니다.

## 설치와 실행

Windows에서 Python 3(Tkinter 포함), AutoHotkey v2, Node.js를 설치하세요. 웹 단축키를 쓰려면 Chrome도 필요합니다. PowerShell에서 저장소 폴더로 이동해 아래 명령을 실행하세요. 자동 실행이 설치 경로를 사용하므로 설치 후에는 폴더를 같은 경로에 유지하세요.

```powershell
.\install.ps1
```

바탕화면의 **단축키 관리자** 바로 가기로 열 수 있습니다. Windows 로그인 시 최소화된 상태로 시작합니다. 작업 스케줄러의 `ShortcutDesk Watchdog` 작업은 앱이 종료되었을 경우 1분 간격으로 다시 실행을 시도합니다. 앱은 AutoHotkey 엔진이 종료되거나 상태 신호가 18초 동안 들어오지 않으면 엔진을 다시 시작합니다. 자동 실행을 끄려면 시작 프로그램의 **단축키 관리자** 바로 가기와 작업 스케줄러의 해당 작업을 모두 제거하세요.

## 단축키

- `ggg`는 Chrome의 GitHub 탭을 열거나 찾아 전환합니다.
- 카카오톡과 창 이동·투명도 단축키가 기본 제공됩니다. **편집**에서 입력 방식과 내용을 확인할 수 있습니다.
- 브라우저 주소를 직접 등록하려면 **+ 단축키 등록**에서 문자 입력이나 키 조합을 지정하고 아래처럼 작성하세요. JavaScript는 이 PC에서 실행되므로 출처와 동작을 확인한 코드만 등록하세요.

```javascript
await shortcut.open("https://example.com/");
```

기본 제공 사내 사이트 단축키 `jjj`, `ttt`, `ppp`, `mmm`을 쓰려면 `data/sites.json`에 본인의 주소를 넣고 앱의 **관리 → 단축키 엔진 다시 시작**을 누른 뒤 필요한 항목을 켜세요.

```json
{
  "jenkins": "https://jenkins.example.com/",
  "dev": "https://dev.example.com/",
  "portal": "https://portal.example.com/",
  "mobile": "http://localhost/mobile/"
}
```

개인 주소와 사용자 단축키는 `data/`에 저장되며 Git에 포함되지 않습니다. 설정과 엔진 문법을 확인하려면 `python -B app.pyw --check`를 실행하세요.
