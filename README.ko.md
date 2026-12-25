# NDEX — 사진 워크플로 스위트

[English](README.md)

**0.9.11 베타 · 개발 버전**

사진 작업 흐름(백업 → 선별 → 원본 추출 → RAW 편집 → 프레임·내보내기)을 위한 Windows·Linux 데스크톱 유틸리티입니다.

각 앱은 혼자 실행할 수 있고, XMP 사이드카와 공용 설정으로 연동됩니다. Evoto 7.3.5에서 RAW XMP 별점과 명시적 다시 읽기를 확인했습니다. NDEX의 사용자 정의 라벨·Pick은 Evoto 색상·선택 플래그로 변환되지 않으며, Lightroom 연동은 아직 검증하지 않았습니다.

지금은 **공개 베타**이며 1.0 안정판이 아닙니다. EXE는 코드 서명이 없어서 Windows SmartScreen이 경고할 수 있습니다. 안정 릴리스 전에 더 바뀔 수 있습니다.

## 공개 베타

- 0.9.11 패키지는 Windows 설치본, 포터블 ZIP, 실험적 Linux x86-64 압축 파일로 구성됩니다. [공개 릴리스 목록](https://github.com/electroaria7/NDEX/releases)
- GitHub 태그 `v1.0.0` / `v1.0.1`은 같은 베타 줄에 안정 버전 번호를 붙인 기록입니다. `v0.9.6`을 포함한 과거 다운로드는 별도로 유지합니다.
- 이미 `NDEX_Setup_1.0.1.exe`를 설치했다면 `0.9.11`을 설치하기 전에 제거하세요. Windows는 `0.9.11`을 `1.0.1`보다 낮은 버전으로 봅니다.
- [버전별 변경 기록](PATCH_NOTES.md)

## 빠른 시작

**0.9.11 주요 변경**

- Image Manager가 촬영 시각의 소수 초를 보존해 연사 사진을 촬영 순서대로 정렬합니다. **B**를 누르고 최대 촬영 간격을 0.3초부터 5초 사이에서 고르세요. 이전 버전에서 만든 카탈로그는 첫 스캔 때 촬영 시각만 한 번 다시 읽습니다. 미리보기, 별점과 채택 표시는 그대로입니다.
- 비교 창이 바로 열리고 사진은 백그라운드에서 불러옵니다. **100%** 버튼이나 두 번 클릭으로 실제 픽셀을 확인하세요. 원본 해상도는 필요할 때 불러오며 창마다 배율을 표시합니다. RAW 파일은 내장 미리보기로 표시하고 그 사실을 알려 줍니다. **4장 보기**는 기준 사진과 비교 사진 세 장을 나란히 놓습니다. 연사 비교는 이 배치로 열립니다.
- 비교 창에서 확인할 부분을 우클릭하면 모든 사진의 같은 영역 선명도를 측정합니다. 가장 선명한 사진이 100입니다. **선명도순 정렬**은 비교 대상 전체를 측정해 선명한 사진을 앞으로 옮깁니다. 점수는 크기가 같은 사진끼리만 비교할 수 있습니다.
- RAW 출력물의 EXIF에 촬영 시각(소수 초와 UTC 오프셋 포함)과 셔터 속도를 기록합니다.
- RAW 일괄 작업이 파일을 쓴 직후 중단되어도 재개할 때 같은 사진을 `_NDEX_2`로 다시 만들지 않습니다.
- AI 노이즈 제거의 자동 모드는 NVIDIA CUDA, Intel GPU, CPU 순서로 시도합니다. 런처 **설정 → AI 노이즈 제거 장치 테스트**는 선택한 장치로 시험 프레임을 별도 프로세스에서 처리해 CPU 결과와 비교하고 두 처리 시간을 보여 줍니다.
- Frame 프로젝트가 프로젝트 파일 기준 상대 경로도 저장하므로 프로젝트와 사진을 함께 옮길 수 있습니다. 사진을 찾지 못하면 옮긴 폴더를 지정하거나 나머지만 여세요.

**언어와 성능**

- 런처 하단 **설정**에서 언어와 성능을 관리합니다. 한국어와 영어를 지원하며 변경한 언어는 런처에 즉시 적용됩니다. 다른 앱은 다시 열어 주세요.
- **자동**은 CPU와 메모리에 따라 절전·균형·고성능 중 하나를 선택합니다. RAW 디테일 처리와 CPU 기반 AI 추론의 스레드 수, AI 장치, RAW와 Frame의 미리보기 크기를 따로 지정할 수 있습니다. AI 장치를 자동으로 두면 GPU를 사용할 수 없을 때 CPU로 전환합니다.
- Image Manager, RAW, Frame의 썸네일 화질과 앱별 메모리 한도를 설정할 수 있습니다. Frame의 캐시 폴더와 용량 한도는 **저장 공간 및 진단**에서 변경합니다. 캐시를 비워도 선별 기록과 원본은 유지됩니다. 위치를 옮길 때 이전 캐시는 자동으로 삭제되지 않습니다.

Linux는 실험적 지원입니다. 실제 데스크톱과 SD 카드 작업은 추가 검증이 필요합니다.

취소는 현재 파일의 복사·검증·렌더링 또는 현재 메타데이터 묶음 처리가 끝난 뒤 적용합니다. One 분석 중 닫기를 요청하면 분석 완료를 기다립니다.

**Windows 패키지 (권장)**

1. Windows 포터블 패키지 `NDEX_v0.9.11.zip`을 준비합니다.
2. 압축을 풉니다. `Apps\` 폴더는 그대로 둡니다.
3. `NDEX_Launcher.exe`를 더블클릭합니다.
4. 카드 순서대로 진행합니다: **1. Backup** → **2. Select & Rate** → **3. Extract** → **4. Develop RAW** → **5. Frame & Export**.

**설치본 (`NDEX_Setup_0.9.11.exe`)**

1. 설치 프로그램을 실행합니다. 확인한 64비트 Windows의 기본 경로는 `C:\Program Files (x86)\NDEX`이며, 설치 중 다른 폴더를 선택할 수 있습니다.
2. 시작 메뉴 또는 바탕화면의 **NDEX Launcher**를 엽니다.
3. 같은 다섯 장의 카드로 작업합니다.

**Linux 패키지 (실험적)**

glibc 2.35 이상인 64비트 x86 배포판용입니다(Ubuntu 22.04 이후 등).

1. 압축을 풀고 Launcher를 실행합니다.

   ```bash
   tar xzf NDEX_v0.9.11-linux-x86_64.tar.gz
   ./NDEX_v0.9.11-linux-x86_64/NDEX_Launcher
   ```

2. 앱들이 `_internal`을 함께 사용하므로 폴더를 나누지 마세요.
3. RAW 메타데이터를 읽으려면 Perl이 필요합니다. 데스크톱 배포판에는 보통 Perl과 그래픽 라이브러리가 들어 있습니다. 최소 설치한 Ubuntu·Debian에서는 `sudo apt install perl libgl1 libegl1 fonts-noto-cjk`를 실행하세요. 마지막 패키지는 한글 글꼴입니다.

설정·보정값·로그는 `~/.local/share/NDEX`(또는 `$XDG_DATA_HOME/NDEX`)에 저장됩니다. Ubuntu 22.04와 24.04의 X11 시험용 화면에서 실행을 확인했습니다. 실제 데스크톱, Wayland, Intel GPU 가속, SD카드 사용은 Linux에서 확인하지 않았습니다. 문제가 있으면 GitHub에 알려 주세요.

이 GitHub `main` 브랜치는 **소스 코드**이며 설치 패키지가 아닙니다.

**소스에서 실행 (개발)**

```powershell
pip install -r requirements.txt
python -m ndex_launcher.main
```

one-file EXE는 처음 실행 시 압축 해제 때문에 몇 초 걸릴 수 있습니다.

## 구성 앱

| 앱 | 역할 |
| --- | --- |
| **NDEX Launcher** | 5단계 대시보드, 최근 세션 이어가기, 개별 앱 실행 |
| **NDEX One** | 카메라/SD 카드 → 날짜 구조 백업. 원자적 복사, size/SHA-256 검증, 해시 기반 중복 스킵 |
| **NDEX Image Manager** | JPG/RAW 페어 브라우징, Pick/별점, 셀렉 백업, XMP export |
| **NDEX Auto Selector** | 셀렉 JPG로 RAW 원본 매칭·복제 + XMP 표시 (JPG 별점 승계 지원) |
| **NDEX RAW** | 필름스트립·보정 동기화, 100% 검사, 톤·색상·마스크 편집, PNG/JPEG 일괄 출력 |
| **NDEX Frame** | 완성된 Master를 자르지 않고 캔버스에 배치하고, 색 관리된 Instagram용 JPEG/PNG/WebP를 내보냄 |

지원 RAW: CR3 · CR2 · CRW · ARW · SRF · SR2 · NEF · NRW · DNG
파일명 매칭: Canon `IMG_0001` · Nikon `DSC_0001`/`_DSC0001` · Sony `DSC00001`. 정확한 파일명을 우선하며, 이름을 바꾼 JPG 안의 카메라 ID는 그 ID로 시작하는 RAW와 매칭할 수 있습니다. RAW 앞에 다른 접두사가 있으면 정확한 파일명으로만 매칭합니다.

NDEX Frame 입력: JPG/JPEG · PNG · TIFF. Master와 기존 출력은 덮어쓰지 않습니다.

## 워크플로

```
Camera/SD ─▶ NDEX One ─▶ 날짜 백업 라이브러리
                              │  "Open in Image Manager"
                              ▼
                    NDEX Image Manager ─▶ Pick/별점 ─▶ XMP export
                              │  "Send to Auto Selector"
                              ▼
                     NDEX Auto Selector ─▶ 작업폴더 (RAW + XMP)
                              ▼
                          NDEX RAW ─▶ PNG / JPEG
                              ▼
                          NDEX Frame ─▶ Instagram 배포본
```

## NDEX RAW

Auto Selector에서 **RAW n장 편집**을 누르면 이번에 복사하거나 동일한 파일임을 검증한 사진만 엽니다. **RAW에서 전체 열기**는 작업 폴더 전체를 엽니다. RAW에서 만든 선형 RGB를 미리보기와 원본 해상도 출력에 함께 사용합니다. 보정값은 PC에 따로 저장되고 원본과 XMP는 유지됩니다. 보정은 파일 내용으로 식별하므로 같은 파일을 복제하면 보정도 공유합니다. 기존 사진은 이동 전 원래 위치에서 한 번 열어 주세요.

필름스트립에서 XMP 별점을 필터링하고 Ctrl·Shift로 여러 장을 선택해 보정을 동기화하세요. 100% 보기와 히스토그램으로 결과를 확인하고 색상 탭과 마스크 탭에서 조절할 수 있습니다. **일괄 내보내기**에서 선택한 사진 또는 전체를 16비트 PNG나 JPEG로 저장하고 완성된 PNG들을 Frame에 전달할 수 있습니다. 명령줄 예시는 `python -m ndex_raw --source INPUT --batch OUTPUT --frame`입니다. 자세한 사용법은 소스의 `ndex_raw/README.md` 또는 패키지의 `Docs/NDEX_RAW.md`에 있습니다.

## NDEX Frame

Preview와 Export는 같은 자르지 않는(FIT) 배치를 사용합니다. Frame Preset과 Output Profile은 서로 독립입니다.

기본값: Frame Preset **White 3:4**, Output Profile **Instagram Feed HQ** (1080×1440 JPEG, Quality 95, 4:4:4, sRGB ICC).

| 항목 | 동작 |
| --- | --- |
| **Ratio** | `3:4` · `4:5` · `1:1`, 또는 숫자 입력. **불러온 전체 사진**에 적용 |
| **Background** | White · Bright Gray · Medium Gray · Black 스와치, 또는 **Custom…**. 전체 사진 |
| **Photo Size** | 슬라이더 또는 `80%` · `90%` · `95%`. **선택한 사진**만 |
| **Apply Current Framing to All** | 현재 비율·배경·크기·위치를 모든 사진에 복사 |

**Output Folder**를 고른 뒤 **Export Selected** 또는 **Export All**. 진행 바에 `파일이름 · 현재 / 전체`가 표시됩니다. **Cancel**로 중단합니다. 이미 있는 파일은 skip 또는 자동 rename입니다.

Frame 데이터: `%LOCALAPPDATA%\NDEX\Frame\`  
공통 설정 `frame` 섹션: `%LOCALAPPDATA%\NDEX\config\settings.json`

## 패키지 구성

```
NDEX_v0.9.11\                  설치 위치: C:\Program Files\NDEX\
  NDEX_Launcher.exe           여기서 시작
  SHA256SUMS.txt
  Apps\
    NDEX_One.exe
    NDEX_Image_Manager.exe
    NDEX_Auto_Selector.exe
    NDEX_RAW.exe
    NDEX_Frame.exe
  Docs\
    README.md                 영어
    README.ko.md              이 파일 (한국어, 같은 내용)
    PATCH_NOTES.md
    NDEX_RAW.md               NDEX RAW 사용 안내
    FRAME_PATCH_NOTES.md
    LICENSE
    TERMS.md
    TERMS.ko.md
    THIRD_PARTY_NOTICES.md
    Licenses\
```

시작 메뉴 **NDEX**에 1–5단계 바로가기와 Launcher가 있습니다. Linux 압축 파일은 최상위 폴더에 프로그램 6개와 `_internal/`, `Docs/`가 함께 있습니다. 변경점: [PATCH_NOTES.md](PATCH_NOTES.md).

## 빌드

Windows, Python 3.10+, `pip install -r requirements.lock` (Pillow, PySide6, NumPy, rawpy, lensfunpy), PyInstaller 6.11.1. 설치본은 Inno Setup (`ISCC`)이 필요합니다. `-Preview`를 사용하면 `release\NDEX_preview\`에 별도 포터블 빌드를 생성합니다.

```powershell
powershell -ExecutionPolicy Bypass -File .\build_all.ps1
powershell -ExecutionPolicy Bypass -File .\build_all.ps1 -Installer
```

결과: `release\NDEX_v0.9.11\` (포터블)과 `release\NDEX_Setup_0.9.11.exe`.

Linux 패키지는 `build/linux/Dockerfile` 컨테이너에서 만듭니다. CI도 PR마다 같은 방식으로 빌드합니다.

```bash
cp requirements.lock build/linux/ && docker build -t ndex-linux build/linux
docker run --rm -v "$PWD:/work" ndex-linux python3 build/linux/build_linux.py release
```

```powershell
python -m ndex_launcher.main
python main.py
python -m dsb_image_manager.main
python -m ndex_auto_selector.main
python -m ndex_raw
python -m ndex_frame
```

## 테스트

```powershell
python -m unittest discover -s tests
python -m unittest discover -s dsb_image_manager\tests
python -m unittest discover -s ndex_auto_selector\tests
python -m unittest discover -s ndex_launcher\tests
python -m unittest discover -s ndex_raw\tests
python -m unittest discover -s ndex_frame\tests
powershell -ExecutionPolicy Bypass -File .\ndex_frame\tests\smoke_packaged.ps1
```

## 저장소 구조

```
ndex_common/          공유 모듈 — xmp · rating · launch · settings · branding · version
src/ + main.py        NDEX One
dsb_image_manager/    NDEX Image Manager
ndex_auto_selector/   NDEX Auto Selector
ndex_raw/             NDEX RAW
ndex_frame/           NDEX Frame
ndex_launcher/        NDEX Launcher
build/, *_package.ps1 PyInstaller / Inno Setup
vendor/exiftool/      ExifTool (CR3 메타데이터·프리뷰)
```

## 라이선스와 사용자 약관

NDEX는 [MIT License](LICENSE)의 무료 오픈소스입니다. 설치하거나 실행하면 [사용자 약관](TERMS.ko.md) ([English](TERMS.md))에 동의한 것으로 봅니다.

사진은 사용자 컴퓨터에 남습니다. 보증은 없습니다. Qt/PySide6, Pillow, ExifTool은 각자 라이선스를 따르며 `THIRD_PARTY_NOTICES.md`를 보세요.
