윈도우 커스텀 빌더 — 배포용 패키지 (제작자용 안내)
====================================================
제작자: 장주영 (Jang Juyoung) · 2026-11-28

■ 이 패키지가 무엇인가
  특정 회사·조직 전용 프로그램과 제품키를 모두 뺀, 누구나 받아 쓸 수 있는
  '범용 윈도우 11/10 무인 설치 GUI 빌더'입니다.
  · 화면 위쪽에 '제작자 Jang Juyoung' 표기, 오른쪽 위 [♥ 후원하기] 버튼
  · 오른쪽 첫 카드에 후원 영역 (Buy Me a Coffee · 카카오페이 QR · 송금 링크)
  · 'GitHub 베스트 오픈소스' 카드 8종 (실제 릴리스 주소/winget ID 확인본)
  · [GitHub 인기 저장소(Trending) 보러가기] 버튼


■ 설치형(Setup.exe) 만들기 — 리눅스·윈도우 어디서든
  python3 build_setup.py
     → dist\WinCustomBuilder-Setup-v1.1.0.exe  (약 15MB)
  · 윈도우용 파이썬 3.12(tkinter·tcl/tk 포함)를 함께 넣어, 파이썬이 없는 PC 에서도
    창이 바로 뜨게 만듑니다. (윈도우 embeddable 파이썬에는 tkinter 가 없어 안 됩니다)
  · 설치 위치는 내 계정 폴더(%LOCALAPPDATA%\WinCustomBuilder), 설치에 관리자 권한 불필요.
  · ISO 제작에 필요한 관리자 권한은 프로그램을 열 때 스스로 요청합니다
    (WinBuilder.pyw 의 relaunch_as_admin — 거절하면 권한 없이 창은 뜽니다).
  · python3 build_setup.py --verify 로 만든 설치 파일 안을 다시 열어
    tkinter·tcl/tk·프로그램 파일이 들어갔는지, 회사 전용 정보·개인정보·시크릿이 없는지 확인합니다.
  · 인터넷이 필요합니다 (윈도우용 파이썬 1회 내려받기, build\cache 에 남습니다).


■ 배포 파일(exe) 만들기 — 윈도우 PC 에서
  1. 이 폴더를 통째로 윈도우 PC 에 풉니다.
  2. build_exe.bat 더블클릭
     · 파이썬이 없으면 멈추지 않습니다 — winget(또는 python.org 공식 설치 파일)으로
       Python 3.12 를 무인 설치(/quiet PrependPath=1, tcl/tk 포함)한 뒤 빌드까지 이어서 합니다.
     · 인터넷이 필요합니다 (파이썬·PyInstaller 내려받기).
  3. 결과
       dist\WinCustomBuilder\WinCustomBuilder.exe   ← 실행파일 (관리자 권한 요청)
       dist\WinCustomBuilder\setup\ · 프리셋\ · tools\ · 후원_QR.png · 사용법.txt ...
       Win_Custom_GUI_Builder_Public.zip            ← 이 zip 하나만 올리면 됩니다
  4. build_exe.bat 이 build_check.py 로 빠진 파일을 자동 점검합니다.


■ 배포 전에 꼭 해 볼 것
  □ dist\WinCustomBuilder\WinCustomBuilder.exe 실행 → 창이 뜨고
     위쪽에 '제작자 Jang Juyoung' 과 [♥ 후원하기] 가 보인다
  □ [♥ 후원하기] → QR 그림과 [Buy Me a Coffee]·[송금 링크] 버튼이 나온다
  □ GitHub 베스트 카드에 8개가 보이고, [저장소] 버튼이 GitHub 페이지를 연다
  □ 체크한 유틸만 내려받는지 (예: LocalSend 만 체크 → 추가설치 폴더에 LocalSend 만)
  □ [설정만 점검] → 빌드준비 폴더에 autounattend.xml·install_apps.ps1 이 생긴다
  □ 백신이 exe 를 막지 않는다 (PyInstaller exe 는 가끔 오탐이 있습니다 — 서명 없음)
  □ 파이썬이 없는 PC 에서 build_exe.bat 을 눌러도 파이썬 자동 설치 → 빌드까지 이어진다


■ 후원 설정 (바꾸고 싶을 때)
  win_builder_core.py 의 DONATE_URLS
    "bmc":      https://buymeacoffee.com/ju78young
    "kakaopay": https://qr.kakaopay.com/281006011000015568749138
  후원 QR 그림 파일 이름은 DONATE_QR_NAME = "후원_QR.png" (같은 폴더에 두면 됩니다)


■ GitHub 베스트 목록 (win_builder_core.py 의 GITHUB_BEST)
  설치 파일이 있는 것 — 저장소의 '최신 릴리스'에서 asset 이름으로 찾습니다.
    PowerToys    microsoft/PowerToys            ^PowerToysSetup-.*-x64\.exe$
    LocalSend    localsend/localsend            ^LocalSend-.*-windows-x86-64\.exe$
    ShareX       ShareX/ShareX                  ^ShareX-.*-setup-x64\.exe$
    Flow Launcher  Flow-Launcher/Flow.Launcher  ^Flow-Launcher-Setup\.exe$
    QuickLook    QL-Win/QuickLook               ^QuickLook-[\d.]+\.msi$
    UniGetUI     marticliment/UniGetUI          ^UniGetUI\.Installer\.x64\.exe$
  설치 파일이 없어 winget 으로 받는 것
    EarTrumpet   File-New-Project.EarTrumpet
    NanaZip      M2Team.NanaZip
  ※ 저장소 이름이 바뀌면(예: UniGetUI 는 Devolutions 로 이전) GitHub 가 넘겨주므로
    그대로 동작합니다. 그래도 실패하면 tests\test_github_best_online.py --online 으로 확인하세요.


■ 이 폴더의 파일
  [프로그램]
    WinBuilder.pyw          창 프로그램
    win_builder_core.py     엔진 (ISO 찾기, 무인 파일 생성, 내려받기, GitHub 베스트 목록)
    _build_iso.ps1          ISO 제작 엔진 (마운트·복사·oscdimg)
    build_config.ini        명령줄 방식 설정
    실행.bat                창 열기 (exe 가 있으면 exe 를 엽니다)
    build_custom_win11_iso.bat  창 없이 설정 파일로 만드는 예전 방식
    setup\                  ISO 안에 들어갈 스크립트 원본 (app_lib.ps1 · extra_apps.ps1 · set_network.ps1)
    프리셋\                 사무용_추천 · 순정_최소설치
    추가설치\               여기에 .exe/.msi 를 넣으면 목록에 나타남
    tools\                  oscdimg.exe 를 직접 넣어 둘 수 있음

  [빌드]
    build_exe.bat           PyInstaller 로 WinCustomBuilder.exe 만들기
    WinCustomBuilder.spec   빌드 설정 (배포 폴더에 무엇을 복사할지 포함)
    build_check.py          배포 폴더 점검 (build_exe.bat 이 자동 실행)
    아이콘.ico / 아이콘.png  실행파일 아이콘 (직접 그린 것 — tests\make_icon.py)

  [안내·법]
    사용법.txt              사용자에게 주는 설명서
    UI_배치도식.png         화면 배치 도식 (이미지) — 배포 글에 함께 올려도 됩니다
    사용_조건_및_면책.txt    프로그램 이용 조건 (배포 시 함께 넣으세요)
    THIRD_PARTY_LICENSES.txt 오픈소스·프리웨어 고지
    후원_QR.png             카카오페이 송금 QR

  [검사]
    tests\run_tests.py      자동 테스트 전체 (엔진·화면 대역·빌드 파일·GitHub 베스트)
    tests\run_tests.py --online  내려받기 주소까지 실제로 확인 (인터넷 필요)
    tests\make_ui_diagram.py     UI_배치도식.png 다시 그리기 (matplotlib)
    tests\make_icon.py          아이콘.ico/.png 다시 만들기 (Pillow)


■ 개인정보·보안 확인
  · 특정 회사·조직 전용 프로그램, 제품키·CI, 회사 이름이 코드·설정·안내문에 없습니다.
    (tests\run_tests.py 의 test_no_company_traces 가 검사합니다)
  · 프로그램이 모으는 개인정보 없음 · 자동 전송 없음 · 계정 로그인 없음
