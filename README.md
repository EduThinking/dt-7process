# 디자인 씽킹 7프로세스 워크숍룸

디자인 씽킹 7단계(이해하기 → 관찰하기 → 관점 정의하기 → 아이디어 발상하기 → 프로토타입 만들기 → 테스트하기 → 회고하기)를 걸어 다니며 둘러보는 3D 맵입니다.

![워크숍룸 전체 화면](docs/overview.png)

![1번 이해하기, 2번 관찰하기 방](docs/rooms-1-2.png)

## 실행

`index.html`과 `room*.json`, `room*.jpg`를 같은 폴더에 두고 웹 서버로 엽니다. 파일을 더블클릭해서 열면 모델을 불러오지 못합니다.

```
python3 -m http.server 8000
```

브라우저에서 `http://localhost:8000` 으로 접속합니다. Vercel 같은 정적 호스팅에 그대로 올려도 됩니다.

## 조작

- 방향키, WASD: 이동
- 바닥 클릭: 그곳으로 걷기
- Space: 의자에 앉기, 일어나기
- Q, E 또는 Shift+드래그: 화면 회전
- 드래그: 화면 옮기기
- 휠: 확대, 축소
- 숫자 1~7: 그 방으로 이동

## 파일

| 파일 | 내용 |
|---|---|
| `index.html` | 맵 페이지. three.js로 화면을 그리고 이동, 충돌, 앉기를 처리합니다. |
| `room1.json` ~ `room7.json`, `roomp.json` | 방 7개와 입구 광장의 3D 모델(GLB를 gzip으로 압축해 base64로 담은 것) |
| `room1.jpg` ~ `room7.jpg`, `roomp.jpg` | 블렌더에서 조명을 구운 그림(모델에 입히는 텍스처) |
| `blender/rooms.py` | 방을 만들고 굽는 블렌더 스크립트 |

## 방 다시 굽기

블렌더의 파이썬 모듈(`bpy`)이 필요합니다.

```
pip install bpy numpy pillow
python3 blender/rooms.py 1 2048 24    # 방 번호(1~7, 광장은 p), 그림 크기, 샘플 수
```

스크립트 안의 `OUT` 경로 아래 `out/` 폴더에 `room1.json`, `room1.jpg`가 만들어집니다. 방 하나에 4~8분쯤 걸립니다.
