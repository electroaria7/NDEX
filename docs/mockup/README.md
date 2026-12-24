# NDEX 사진 작업실 목업

브라우저에서 [index.html](index.html)을 열면 RAW 편집 화면에서 시작합니다. 별도 설치나 인터넷 연결이 필요 없습니다. 왼쪽 위 NDEX 로고로 작업 홈을 열 수 있습니다.

작업 순서는 **백업 → 사진 선별 → RAW 추출 → RAW 편집 → 프레임**입니다. 기존 Windows 앱 4개에 RAW 편집을 추가해 한 작업창에서 오가는 시안입니다. 백업·XMP 저장·RAW 추출·내보내기는 확인과 완료 화면만 보여 줍니다. 새로고침하면 편집 내용과 작업 기록이 초기화됩니다.

## RAW 편집 체험

첫 화면은 ‘선명하게’ 프리셋을 적용한 예시입니다. 사진 가운데 경계선을 드래그하면 같은 구도에서 보정 전후를 비교할 수 있습니다. [사진 선별부터 시작](index.html#select)하면 초기 보정이 없는 상태로 열립니다.

- **기본 보정**에서 노출, 대비, 하이라이트, 어두운 영역, 흰색과 검정 계열, 색온도, 색조, 채도를 조절합니다. 슬라이더를 더블클릭하면 그 값만 초기화됩니다.
- **크롭 · 수평**에서 비율을 선택하거나 모서리를 끌어 크기를 정합니다. 안쪽을 드래그하면 구도가 이동합니다. 기울어진 수평선 위에 기준선을 그리거나 각도를 직접 조절할 수 있습니다.
- **프레임으로 이동**하면 편집한 구도와 색상이 유지됩니다. 원본 JPG로 작업하려면 사진 선별 화면에서 파일명 옆 메뉴의 ‘프레임에서 JPG 열기’를 선택합니다.

ARW 파일명과 촬영 정보는 예시입니다. 보정과 크롭은 브라우저에서 JPEG 샘플에 적용되며, 실제 RAW 디코딩이나 파일 저장은 수행하지 않습니다. 사진별 편집 기록은 현재 세션에서만 유지됩니다.

| 작업 | 단축키 |
| --- | --- |
| 이전 사진, 다음 사진 | ←, → |
| 선택, 보류, 제외, 표시 해제 | P, M, X, U |
| 별점 | 0~5 |
| 격자, 두 장 비교, 집중 모드 | G, C, F |
| RAW 편집에서 전후 비교, 크롭 전환 | Y, R |
| 선별 또는 편집 실행 취소, 다시 실행 | Ctrl+Z, Ctrl+Y |

## 샘플 이미지

내장 imagegen 도구로 생성해 JPEG로 저장했습니다. 촬영 정보는 예시이며 RGB 히스토그램은 로컬 파일에서도 표시되도록 샘플 이미지에서 미리 계산했습니다. 로고는 프로젝트의 [기존 워드마크](../../assets/branding/ndex_wordmark_header.png)를 사용합니다.

<details>
<summary>대표 사진 생성 프롬프트 · <code>images/cadini.jpg</code></summary>

Photorealistic editorial travel landscape photograph, wide horizontal 16:10 aspect ratio, one single full-bleed image with no graphics. The Italian Dolomites, the jagged limestone spires of the Cadini di Misurina range in dramatic orange-gold alpenglow, some soaring summits in sunlight and some in deep shade, layered mist-filled blue slate mountain ridges disappearing into brilliant warm atmospheric haze at the left. From a slightly elevated vantage a narrow winding pale dirt hiking trail leads from lower right over a rich dark green and amber grassy knife-edge ridge to a lone small, clearly distinguishable hiker seen from behind in a vivid vermilion-orange trekking jacket and dark hiking pants, standing peacefully at the end of a grassy outcrop just left of center in the lower middle of frame, looking out across the valley, tiny human figure about 5% of image height. Backlit wisps of peach cloud, elegant pale luminous sky, moody deep shadow, majestic vertical rock faces with beautifully detailed geology filling the upper right two thirds of composition, late sunset side light coming from outside the left edge. Tasteful fine grain and natural film color, atmospheric depth, clean dynamic composition, extraordinary sense of scale. Shot on a Sony full-frame high-resolution camera, 35mm lens. Premium fine art landscape print, candid, realistic and crisp, no HDR halos, no fake bokeh, no sun disk, no other hikers, no text, no typography, no watermark, no border.

</details>

<details>
<summary>필름스트립용 사진 9컷 생성 프롬프트 · <code>images/dolomites.jpg</code></summary>

Create ONE high-resolution photographic contact sheet texture atlas, landscape format 3:2 overall. STRICT GEOMETRY a regular 3 by 3 grid, three columns and three rows of NINE distinct equal-sized 3:2 landscape photographs. All 9 photos are precisely flush edge-to-edge, exact thirds of the canvas, absolutely no borders or gaps or spacing around or between them. Each photo is a separate stunning professional editorial alpine travel photograph from an early autumn photography trip to the Italian Dolomites. Each different, curated as a cohesive set. Distinguish each with very different compositions. Artful, authentic premium outdoor magazine photography in crisp, finely detailed color film, deep dark forest greens, blue slate, mist, amber light. Row one, left to right: 1. turquoise Lake Braies ringed by dark pine forest and silver mountains reflected in the water, a single small wooden boat on the lake. 2. distant moody golden sunlit jagged peaks rising through thick bands of blue mist over dark pines. 3. A-frame tiny wooden hut in vibrant green sloped meadow under peaks with warm side light. Row two: 4. steep aerial view of a winding hairpin road through deep green forest. 5. beautiful close profile of an alpine ibex with long curved horns in warm side light against a pale misty background. 6. small distant adult trekker in a bright orange coat walking a narrow grassy alpine ridge trail seen from behind against towering mountains at sunset. Row three: 7. telephoto abstract close shot of many overlapping layers of misty blue mountain ridges receding against pink sky. 8. a solitary tiny Italian chapel with a steeple on a rolling green hillside backed by dark pine forest in sunset light. 9. Atmospheric alpine pink evening with a famous trio of imposing Tre Cime peaks and reflection on still lake at blue hour. All three rows and columns aligned as perfectly as mathematically possible and photos the same size. Absolutely NO writing, NO captions, NO numbers, NO graphics, NO borders, NO padding.

</details>
