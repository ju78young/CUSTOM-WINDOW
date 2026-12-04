# 윈도우 커스텀 빌더 (Win Custom GUI Builder)

**체크만 하면 내 입맛대로 설치되는 윈도우 11 / 10 무인 설치 ISO 제작기** — 무료 배포

원본 윈도우 ISO는 건드리지 않고, 무인 설치 응답 파일(`autounattend.xml`)과 설치 스크립트만 더해
**새 ISO**를 만들어 줍니다. 체크한 프로그램은 윈도우 설치가 끝나고 처음 로그온할 때 조용히 설치됩니다.
모든 선택은 화면의 체크박스로 하며, 체크한 것만 ISO에 들어갑니다.

![화면 배치 도식](UI_배치도식.png)

---

## 주요 기능

- **체크박스 GUI** — 윈도우 판(Pro/Home), 계정 이름, 컴퓨터 이름, 파티션 방식을 창에서 고릅니다.
- **프로그램 골라 담기** — 폴더에 있는 `.exe` / `.msi`를 자동으로 찾아 목록에 올리고, 체크한 것만 자동 설치합니다.
- **오픈소스·프리웨어 유틸 내려받기** — 7-Zip, Notepad++, VLC, HandBrake, ImageGlass, KeePassXC,
  ONLYOFFICE, Rufus, 팟플레이어, Everything, Google Drive, iCloud를 체크 한 번으로 받아 넣습니다.
- **GitHub 베스트 오픈소스 8종** — [아래 표](#github-베스트-오픈소스-8종) 참고. 최신 릴리스 주소를 자동으로 찾고,
  내려받기가 막히면 `winget` 설치로 알아서 넘어갑니다.
- **윈도우 기본 앱 정리** — OneDrive, Xbox, Bing, Teams, Clipchamp, Copilot 등 26종 중 체크한 항목만 제거합니다.
- **무인 설치 응답 파일 자동 생성** — 한국어, 대한민국 표준시, 로컬 관리자 계정 자동 생성, TPM·RAM·보안부팅 검사 우회,
  MS 계정 우회(BypassNRO), 첫 로그온 자동 로그인까지 선택한 대로 만들어 집니다.
- **USB 사후 추가** — ISO를 구운 뒤에도 USB 루트의 `ExtraApps` 폴더에 설치 파일을 넣으면 설치 때 자동으로 설치됩니다.
- **수동 IP(유선 랜)** — 창에서 IP·서브넷 마스크·게이트웨이·DNS를 넣으면 첫 로그온에 프로그램 설치보다 먼저 적용합니다.
  형식이 틀리거나 게이트웨이가 다른 대역이면 ISO를 만들기 전에 알려 줍니다. USB 루트의 `network.ini`가
  ISO에 넣은 값보다 먼저 적용되므로, PC마다 ISO를 다시 만들지 않고 메모장으로 IP만 바꿀 수 있습니다
  (Ventoy USB도 같은 방식). 적용에 실패하면 자동 IP(DHCP)로 되돌리고 설치는 계속합니다.
  결과는 `C:\SetupLogs\network.log`, 바탕화면의 ‘네트워크 다시 설정’ 바로 가기로 다시 실행할 수 있습니다.
- **프로그램마다 설치 방식을 고름** — 목록에 설치 파일 종류(MSI · Inno Setup · NSIS · 알 수 없음)를 표시하고,
  프로그램마다 `자동 설치 / 직접 설치 / 복사만`을 고릅니다. 무인 옵션(예: `/S`)도 직접 넣을 수 있습니다.
  방식을 알 수 없는 파일은 시험 실행하지 않고 기본이 ‘직접 설치’이며, 바탕화면의 `직접 설치` 폴더로 복사만 됩니다.
  자동 설치가 실패한 파일도 같은 폴더로 옮깁니다(다음 로그온에 설치 창을 자동으로 다시 여는 예약은 없앴습니다).
- **설치 시간 줄이기** — 프로그램마다 제한 시간을 기본 10분(큰 프로그램 20분)으로 줄이고, 넘기면 자식 프로세스까지
  끝낸 뒤 다른 옵션으로 다시 시도하지 않습니다. 첫 로그온에 `winget`이 없으면 App Installer 등록을 요청하고
  최대 5분 기다립니다. 끝나면 프로그램별 성공/실패와 걸린 시간을 로그에 요약합니다.
- **프리셋** — `사무용_추천`, `순정_최소설치`가 들어 있고, 내 설정(네트워크·설치 방식·무인 옵션 포함)을 이름 붙여 저장할 수 있습니다.
- **설치 실패 대비** — 자동 설치가 실패한 프로그램은 `C:\SetupLogs\install_apps.log`에 남고,
  설치 파일은 바탕화면의 `직접 설치` 폴더로 옮겨 두어 사용자가 직접 실행할 수 있습니다.

## 빠른 시작

**설치형 — 권장**

1. **내려받기** — [Releases](https://github.com/ju78young/CUSTOM-WINDOW/releases/latest)에서
   `WinCustomBuilder-Setup-v1.1.0.exe`를 받아 더블클릭합니다.
   파이썬이 없어도 창이 바로 뜹니다(파이썬 3.12 + tkinter가 함께 설치됩니다).
   내 계정 폴더(`%LOCALAPPDATA%\WinCustomBuilder`)에 설치되며 설치에 관리자 권한은 필요 없습니다.
   바탕화면·시작 메뉴 바로가기와 제거 프로그램(Windows 설정 → 앱)이 함께 만들어집니다.
2. **실행** — 바탕화면의 **윈도우 커스텀 빌더** 아이콘을 누르고, 관리자 권한을 묻으면 **[예]**.
   (ISO 제작에 필요한 권한이라 열 때 한 번 묻습니다. [아니오]를 눌러도 창은 열립니다.)
3. **원본 ISO 넣기** — 마이크로소프트 공식 페이지에서 받은 윈도우 11/10 ISO를 설치 폴더(또는 그 위 폴더)에 둡니다.
   창의 `[Windows 11]` / `[Windows 10]` 버튼이 공식 다운로드 페이지를 열어 줍니다.
4. **고르기** — 판·계정·프로그램·정리할 기본 앱을 체크합니다.
5. **제작** — `▶ 커스텀 ISO 제작 시작`을 누릅니다. 진행률과 로그가 오른쪽에 표시됩니다.
6. **USB 만들기** — 완성된 ISO를 Rufus나 [Ventoy](https://www.ventoy.net)로 USB에 넣고 부팅합니다.

**무설치(소스 판)** — 설치 없이 쓰려면 `WinCustomBuilder-v1.1.0.zip`을 받아 압축을 풀고
`실행.bat`을 더블클릭합니다(파이썬이 없으면 자동 설치).

> Ventoy를 쓸 때는 부팅 메뉴에서 `Boot in normal mode`를 고르세요. 그래야 `autounattend.xml`이 정상 동작합니다.

### 준비물

| 항목 | 내용 |
| --- | --- |
| 운영체제 | 윈도우 10 / 11 (64비트) |
| 원본 ISO | 마이크로소프트 공식 윈도우 11 또는 10 ISO |
| 여유 공간 | 25GB 이상 (원본 ISO + 작업 폴더 + 결과 ISO) |
| 권한 | ISO 제작 시 관리자 권한 (설치에는 필요 없음 — 프로그램이 열 때 한 번 묻습니다) |
| USB | 16GB 이상, NTFS 포맷 |
| 기타 | ISO 제작 도구(`oscdimg.exe`)가 없으면 Microsoft ADK 배포 도구를 자동으로 내려받아 설치합니다(인터넷 필요) |

## 설치형(Setup.exe) 만들기 (선택)

리눅스·윈도우 어디서든 만들 수 있습니다 (NSIS 3.11 + 윈도우용 파이썬 3.12를 묶음).

```bash
python3 build_setup.py             # dist/WinCustomBuilder-Setup-v1.1.0.exe
python3 build_setup.py --stage only   # 묶을 내용만 만들고 멈춤
python3 build_setup.py --verify       # 만든 Setup.exe 안을 다시 열어 구성 검사
```

설치형에는 **윈도우용 파이썬 3.12(tkinter·tcl/tk 포함)** 와 프로그램 파일·프리셋·작업 폴더가 들어갑니다.
윈도우 임베디드(embeddable) 파이썬에는 tkinter/tcl/tk가 빠져 있어 창이 뜨지 않으므로,
설치형 배포판(python-build-standalone)을 그대로 씁니다.

## exe로 만들기 (선택)

파이썬이 설치되어 있지 않아도 됩니다. `build_exe.bat`을 더블클릭하면

1. `py` 런처 → `python`(PATH) → 설치 폴더 순서로 파이썬을 찾고,
2. 없으면 `winget`(또는 python.org 공식 설치 파일)으로 **Python 3.12를 무인 설치**한 뒤,
3. PyInstaller로 빌드까지 이어서 진행합니다.

결과물은 `dist\WinCustomBuilder\WinCustomBuilder.exe` (관리자 권한 요청, 아이콘 포함)이며,
`build_exe.bat`이 `build_check.py`로 빠진 파일이 없는지 자동 점검합니다.

## GitHub 베스트 오픈소스 8종

| 프로그램 | 저장소 | 라이선스 | 설명 |
| --- | --- | --- | --- |
| Microsoft PowerToys | [microsoft/PowerToys](https://github.com/microsoft/PowerToys) | MIT | 화면 분할·이름 일괄 바꾸기·색 추출 등 |
| LocalSend | [localsend/localsend](https://github.com/localsend/localsend) | MIT | PC·휴대폰 무선 파일 전송 |
| ShareX | [ShareX/ShareX](https://github.com/ShareX/ShareX) | GPL-3.0 | 화면 캡처·녹화·자동 저장 |
| Flow Launcher | [Flow-Launcher/Flow.Launcher](https://github.com/Flow-Launcher/Flow.Launcher) | MIT | Alt+Space 실행·파일 검색 |
| QuickLook | [QL-Win/QuickLook](https://github.com/QL-Win/QuickLook) | GPL-3.0 | 스페이스바로 미리보기 |
| UniGetUI | [marticliment/UniGetUI](https://github.com/marticliment/UniGetUI) | MIT | winget·Store 프로그램 통합 관리 |
| EarTrumpet | [File-New-Project/EarTrumpet](https://github.com/File-New-Project/EarTrumpet) | MIT | 앱별 음량 조절 (Store/winget) |
| NanaZip | [M2Team/NanaZip](https://github.com/M2Team/NanaZip) | MIT | 7-Zip 기반 모던 압축 프로그램 (Store/winget) |

[GitHub 인기 저장소(Trending) 보러가기](https://github.com/trending)

## 폴더 구성

```
WinCustomBuilder.exe        실행파일 (빌드 후)
설치형은 python\\ 폴더 안의 pythonw.exe 로 창을 엽니다
실행.bat                    창 열기 (exe가 있으면 exe를, 없으면 파이썬으로)
WinBuilder.pyw              창 프로그램 (Tkinter)
win_builder_core.py         엔진 — ISO 찾기, 무인 파일 생성, 내려받기, GitHub 베스트 목록
_build_iso.ps1              ISO 제작 엔진 (마운트·복사·oscdimg)
build_config.ini            명령줄 방식 설정
build_custom_win11_iso.bat  창 없이 설정 파일로 만드는 예전 방식
setup\                      ISO 안에 들어갈 스크립트 원본 (app_lib.ps1 · extra_apps.ps1 · set_network.ps1)
프리셋\                     사무용_추천 · 순정_최소설치 (내 프리셋 저장 위치)
추가설치\                   여기에 .exe/.msi를 넣으면 목록에 나타남
tools\                      oscdimg.exe를 직접 넣어 둘 수 있음
build_exe.bat               WinCustomBuilder.exe 빌드
WinCustomBuilder.spec       PyInstaller 빌드 설정
build_setup.py              설치형(Setup.exe) 빌드 — 내장 파이썬 + NSIS
build_check.py              배포 폴더 점검 (build_exe.bat이 자동 실행)
network.ini.sample          수동 IP 예시 파일 (USB 루트에 network.ini로 두고 메모장으로 수정)
tests\                      자동 테스트 · UI 도식/아이콘 생성 스크립트
사용법.txt                  사용자용 설명서 (화면별 사용법·문제 해결)
사용_조건_및_면책.txt       이용 조건과 면책
THIRD_PARTY_LICENSES.txt    함께 설치되는 오픈소스·프리웨어 고지
UI_배치도식.png             화면 배치 도식
후원_QR.png                 카카오페이 송금 QR
```

## 개발자용 — 테스트

```bash
python3 tests/run_tests.py             # 엔진·화면(대역)·빌드 파일·문서 검사 114개
python3 tests/run_tests.py --online    # 내려받기 주소까지 실제 확인 (인터넷 필요)
python3 tests/make_ui_diagram.py       # UI_배치도식.png 다시 그리기 (matplotlib)
python3 tests/make_icon.py             # 아이콘.ico / 아이콘.png 다시 만들기 (Pillow)
```

이 저장소의 검사는 리눅스에서도 돌 수 있게 화면 부분을 대역(fake tkinter)으로 확인합니다.
실제 창 모양과 ISO 제작은 윈도우 PC에서 확인해 주세요.

## 후원

이 프로그램은 무료입니다. 후원은 자발적이며, 후원하지 않아도 기능 제한이나 광고가 없습니다.

- ☕ [Buy Me a Coffee](https://buymeacoffee.com/ju78young)
- 💛 카카오페이 송금 QR — 프로그램 안 `[카카오페이 QR 보기]` (그림 파일 `후원_QR.png`)
- 송금 링크: <https://qr.kakaopay.com/281006011000015568749138>

## 이 프로그램이 하는 일 / 하지 않는 일

**하는 일**

- 원본 ISO는 그대로 두고 무인 설치 응답 파일과 스크립트만 더해 새 ISO를 만듭니다(원본 이미지를 뜯어고치지 않아 오류가 적습니다).
- 선택한 프로그램을 첫 로그온에 조용히 설치하고, 실패하면 로그를 남기고 ‘직접 설치’ 폴더로 모아 둡니다.
- 선택한 수동 IP를 첫 로그온에 유선 랜에만 적용하고, 실패하면 자동 IP로 되돌립니다.
- 선택한 윈도우 기본 앱만 제거합니다.

**하지 않는 일**

- 윈도우 정품 인증을 우회하지 않습니다. 설치한 윈도우는 정품 키나 디지털 라이선스로 인증해야 합니다.
- 원본 ISO 파일을 수정하거나 지우지 않습니다.
- 사용자 몰래 무언가를 설치하지 않습니다 — 체크한 것만 설치합니다.
- 개인정보를 모으거나 보내지 않습니다. 인터넷은 내려받기와 공식 페이지 열기에만 씁니다.

**주의** — ‘디스크 0번 자동 포맷’은 그 디스크의 모든 데이터를 지웁니다. 중요한 자료가 있는 PC에서는
‘직접 고르기(안전)’를 쓰고 백업 후 진행하세요.

## 이용 조건

무료로 배포되며 개인·회사·학교·공공기관에서 모두 쓸 수 있습니다. 만든 ISO의 사용·배포·판매에 제한이 없습니다.
자세한 조건과 면책은 [사용_조건_및_면책.txt](사용_조건_및_면책.txt)를,
함께 설치되는 프로그램의 라이선스는 [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt)를 봐 주세요.

윈도우와 윈도우 ISO는 마이크로소프트의 것입니다. 이 프로그램은 사용자가 가진 원본 ISO에 설정 파일을 더할 뿐,
ISO를 수정·재배포하지 않습니다.

---

만든 사람 **Jang Juyoung** · Python 3.10+ / Tkinter · 무료 배포, 후원은 자발적
