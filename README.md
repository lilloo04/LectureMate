# 📚 LectureMate Lite

**강의 PDF 한 장에서 요약, 핵심 키워드, 복습 퀴즈까지.**

LectureMate Lite는 대학생의 강의 복습을 돕는 오픈소스SW 텀프로젝트입니다. 텍스트 기반 PDF를 업로드하면 강의 내용을 추출하고 한국어 요약, 핵심 키워드, 객관식 퀴즈를 한 화면에서 제공합니다.

## 주요 기능

| 기능 | 설명 |
| --- | --- |
| PDF 텍스트 추출 | PyMuPDF로 본문 추출 및 공백 정리 |
| AI 요약 | KoBART 기반 한국어 요약 및 긴 본문의 분할·계층적 요약 |
| 핵심 키워드 | 다국어 Sentence Transformer와 KeyBERT를 이용해 최대 10개 추출 |
| 객관식 퀴즈 | 규칙 기반으로 최대 5개 문항, 4개 선택지 및 해설 생성 |
| 채점 | 답안 제출 후 정답 수, 문항별 정오답과 해설 표시 |

## 실행 방법

Python 3.11을 권장합니다. Git과 Python이 설치되어 있어야 합니다.

```bash
git clone https://github.com/lilloo04/LectureMate.git
cd LectureMate
python -m venv .venv
```

가상환경 활성화 (운영체제에 맞는 명령 하나만 실행):

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

브라우저에서 [http://localhost:8501](http://localhost:8501)에 접속합니다. 최초 분석 시 Hugging Face 모델 다운로드에 인터넷 연결과 충분한 디스크·메모리가 필요합니다. API 키는 필요하지 않습니다.

## 사용 방법 및 예상 실행 결과

1. **강의 PDF를 업로드하세요**에서 텍스트 기반 PDF를 선택합니다.
2. 분석이 끝나면 **추출된 강의 텍스트 보기**에서 원문을 확인합니다.
3. **AI 요약**과 **핵심 키워드** 영역에서 학습 내용을 확인합니다.
4. **객관식 퀴즈**에서 선택지를 고르고 **답안 제출 및 채점**을 누릅니다.
5. 정답 수와 문항별 해설을 확인합니다.

### 출력 예시 (설명용, 실제 실행 캡처 아님)

입력 PDF에 다음과 같은 내용이 있다고 가정합니다.

> 기업의 내부 환경에는 인적 자원과 조직 문화가 포함된다. 기업의 외부 환경에는 경쟁사와 시장 변화가 포함된다.

| 출력 영역 | 예시 |
| --- | --- |
| AI 요약 | 기업 환경은 내부 자원 및 조직 문화와 외부 경쟁 및 시장 변화로 구성된다. |
| 핵심 키워드 | 기업 환경, 인적 자원, 조직 문화, 경쟁사, 시장 변화 |
| 퀴즈 | 기업의 내부 환경에 포함되는 요소는 무엇인가요? |
| 정답 | 인적 자원과 조직 문화 |
| 채점 | 2문항 중 2문항 정답 (두 문항 모두 맞힌 경우) |

실제 요약·키워드 결과는 모델 및 입력에 따라 달라집니다. 현재 퀴즈는 기업의 내부·외부 환경 분류 문장 패턴을 대상으로 하므로 일반 강의 PDF에서는 문항이 생성되지 않을 수 있습니다.

## 기술 스택

| 구분 | 기술 |
| --- | --- |
| 언어 / UI | Python 3.11 / Streamlit |
| PDF | PyMuPDF |
| 요약 | Hugging Face Transformers, PyTorch, `gogamza/kobart-summarization` |
| 키워드 | KeyBERT, Sentence Transformers, `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` |
| 테스트 / CI | pytest, Ruff, GitHub Actions |

## 처리 흐름

```mermaid
flowchart TD
    A[PDF 업로드] --> B[텍스트 추출]
    B --> C[한국어 요약]
    B --> D[키워드 추출]
    B --> E[규칙 기반 퀴즈 생성]
    C --> F[Streamlit 결과 화면]
    D --> F
    E --> F
    F --> G[답안 제출 및 채점]
```

각 분석 기능은 독립 모듈로 구성되며, 일부 기능에서 오류가 발생해도 다른 기능의 결과를 표시할 수 있습니다.

## 프로젝트 구조

```text
LectureMate/
├── app.py                    # Streamlit UI, 분석 연결 및 채점
├── src/
│   ├── pdf_processor.py      # PDF 텍스트 추출
│   ├── keyword_extractor.py  # 핵심 키워드 추출
│   ├── summarizer.py         # 한국어 요약
│   └── quiz_generator.py     # 객관식 퀴즈 생성 및 검증
├── tests/                    # 단위·통합 테스트
├── docs/CONTRACTS.md         # 모듈 인터페이스
├── .github/workflows/ci.yml  # 자동 검증
├── AGENTS.md                 # AI 에이전트 협업 규칙
└── requirements.txt          # 의존성
```

## 팀원 및 역할

| 팀원 | GitHub | 담당 |
| --- | --- | --- |
| 박시현 (팀장) | [lilloo04](https://github.com/lilloo04) | PDF 추출, 키워드 추출, PR 관리 |
| 차준영 | [juneaustincha-png](https://github.com/juneaustincha-png) | AI 요약 |
| 심현준 | [Shim670](https://github.com/Shim670) | 퀴즈 생성 및 검증 |
| 이주애 | [jeri009](https://github.com/jeri009) | Streamlit UI, 기능 통합 및 채점 |

## 테스트 및 기여 방법

```bash
python -m pip install pytest ruff
python -m compileall -q app.py src tests
ruff check .
python -m pytest -q
```

GitHub Actions에서 문법 검사, 린트 및 자동 테스트를 수행합니다. 기존 전체 통합 CI는 통과했으며, 실제 모델 다운로드 및 한국어 PDF 전체 실행 품질은 별도 검증이 필요합니다.

이슈와 Pull Request를 통한 개선 제안을 환영합니다. 기능 브랜치에서 작업하고 테스트 결과를 PR에 기록해 주세요. [AGENTS.md](AGENTS.md)와 [모듈 계약](docs/CONTRACTS.md)을 준수하고, 모델 가중치·개인정보 포함 PDF·비밀키는 커밋하지 않습니다.

## 지원 범위 및 제한 사항

- 텍스트 기반 PDF만 지원합니다. 스캔 PDF의 OCR은 지원하지 않습니다.
- PDF는 최대 25MB, 200페이지이며 요약 입력은 최대 30,000자입니다.
- 긴 입력은 모델별 처리 한계의 영향을 받습니다.
- 퀴즈는 현재 특정 분류 문장에 한정된 규칙 기반 구현입니다.
- 계정, DB, 별도 서버 배포는 MVP 범위에서 제외합니다.

## 라이선스

프로젝트 소스 코드에는 MIT License 적용을 제안합니다. 팀원 등 권리자의 동의 후 [LICENSE](LICENSE)가 확정되면 해당 조건에 따라 사용, 수정 및 재배포할 수 있습니다. 외부 라이브러리와 사전학습 모델은 각자의 라이선스를 따릅니다.
