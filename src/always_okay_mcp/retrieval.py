"""Local bilingual retrieval. These editorial labels are search hints, never research claims."""
import re
import unicodedata
from collections import defaultdict

# Each row is a set of equivalent search keys. Never expand a user's query into new evidence.
_GROUPS = """
brand branding 브랜드 브랜딩 상표
identity 아이덴티티 정체성
rebranding 리브랜딩
logo 로고 심벌 심볼
product 제품 신제품 상품
experience 경험 체험
design 디자인
typography lettering 타이포그래피 글꼴 서체 활자 폰트
launch rollout 출시 런칭 론칭 론치 런치 공개
sequence order 순서 차례 순차
timing 시점 언제
teaser 티저 예고
packaging package 포장 포장지 패키징 패키지
reference references 레퍼런스 참고 참고한 참고할
copying 모방 복제 베끼기 베끼지
collaboration collaborate 협업 협업할 협력 협업자
audience 고객 관객 대상 청중 타깃 타겟
naming name names 작명 네이밍 이름 이름짓기
brief briefing 브리핑 브리프 의뢰 주문
visual visuals 비주얼 시각
photography 사진 촬영
music 음악 곡
artifact 작품 결과물
styling 스타일링 의상
concept 콘셉트 컨셉 컨셉트 개념
language 언어
communication 소통
marketing 홍보 마케팅
business 사업 비즈니스
organization 조직
execution 실행 제작
industry 산업
culture 문화
aesthetics 미감 미학
career 경력
critique critic review 비평 평가 크리틱
editing edit 편집 다듬기 수정
filler 과장 과장된 수식어
copywriting 카피 문구 카피라이팅 문안 글쓰기 광고문구 홍보문구 슬로건 헤드라인 문장
creative 창작 크리에이티브 크리에이티브디렉션
planning 기획 계획
screen 스크린 디스플레이
poster 포스터 전단 전단지 전단지디자인
print 인쇄 인쇄물 출력
cover 표지 커버 북커버
book 책 교재 서적 단행본
album 앨범 음반
curation 큐레이션 선곡 큐레이터
editorial 편집물 연재 정기 발행
channel 채널 계정 매체별
social sns 인스타그램 인스타 카드뉴스
video 영상 뮤직비디오 비디오 숏폼
team 팀 구성원
staffing 인력 채용 멤버
layout 레이아웃 구도 배치 배열
collateral 배너 썸네일 배너광고
workflow 운영 프로세스 업무
website 사이트 웹사이트 홈페이지 웹페이지 랜딩페이지
app application 앱 어플 애플리케이션 어플리케이션
service 서비스
draft 시안 초안
budget 비용 예산 제작비
constraints constraint 제약 한계 한정된
participation participate 참여 참여하는 참여할
test testing 검증 검증하기 실험
prototype 시제품 프로토타입
feedback 피드백
action 동작 행동 행위
use 사용 사용성 쓰임
gift 선물
subtract subtraction 덜어내기 덜어낼까 덜어 빼기 빼고 덜어내 줄이기 줄이려면 줄여 삭제 삭제하기 삭제해야 버리기 제거 없애기
conventions convention 관습 관행 관례
time 시간
imagination 상상 상상하게
public 공공 공공기관 관공서 민원실 행정
notice sign 안내 표지판 안내문 안내판 공지 공지문
accessibility 접근성
space 여백 빈공간
interface ui ux 화면 첫화면 버튼 모바일 키오스크
onboarding 온보딩 첫방문
navigation 검색 검색창 탐색 메뉴
""".strip().splitlines()
ALIAS = {word: row.split()[0] for row in _GROUPS for word in row.split()}
# A heading in Korean + related concepts, indexed separately from source wording.
HEADINGS = {
    "P01": "존재 이유 목적 출발점 필요성 purpose",
    "P02": "의뢰의 전제 의심 질문 category brief",
    "P03": "고유한 재료 의미 자산 material",
    "P04": "관객 확장 관심 잠재 넓히기 넓히려면 audience",
    "P05": "새로움 차별성 맥락 차별화 newness",
    "P06": "콘셉트 경험 전체 접점 창작 기획 experience",
    "P07": "첫인상 음악 음악에서 출발 첫느낌 앨범 표지 impression",
    "P08": "레퍼런스 변환 모방 다른 매체 번역 translate surface",
    "P09": "의외의 조합 대비 감정 mismatch",
    "P10": "설정 세계관 일관성 통일 coherence",
    "P11": "유행 시대 복고 레트로 지속성 nostalgia",
    "P12": "불필요한 요소 장식 빼기 단순화 간결 정리 essential remove",
    "P13": "직관 이해 쉬운 쉽게 탐색 온보딩 사용성 명료성 직관적 직관적인 가독성 clarity",
    "P14": "시각 요소 화면 디자인 위계 레이아웃 타이포그래피 의미 포스터 표지 배너 인쇄물 스크린 웹사이트",
    "P16": "관습 관행 점검 convention",
    "P17": "브랜드 정체성 로고 일관성 통일 유연성 리브랜딩 채널 연재 flexibility",
    "P18": "작명 카피 과장 홍보 표현 과장된 문구 naming copy",
    "P19": "제품 포장 선물 동작 사용 기능 손 사용성 서비스 앱 책 packaging",
    "P20": "소장 가치 수익 keepsakes",
    "P21": "공개 순서 시점 출시 발표 reveal",
    "P22": "티저 궁금증 호기심 예고 curiosity",
    "P23": "관객 참여 행사 행동 이벤트 participation",
    "P24": "협업 의뢰 전문가 디자이너 전달 briefing",
    "P25": "협업자 장점 개성 팀원 자율성 specialist",
    "P26": "섭외 인선 캐스팅 감각 casting",
    "P27": "환경 조성 연출 조건 촬영 영상 conditions",
    "P28": "피드백 수정 지시 의견 feedback",
    "P29": "예산 제약 인력 마감 일정 비용 자원 deadline",
    "P30": "예술 자본 경영 사업 capital",
    "P31": "조직 구조 권한 운영 팀 구성 인력 authority",
    "P32": "시제품 검증 성과 대안 대비책 실패 fallback proof",
    "P33": "다양성 포트폴리오 복제 큐레이션 portfolio",
    "M01": "작명 이니셜 글자 initials", "M02": "사용 동작 포장 선물",
    "M03": "매체 전환 참고 변환 translating", "M06": "가려 가리기 상상 여백",
    "M07": "개성 인물 디테일", "M08": "강도 채널 인스타그램 연재", "M13": "큐레이션 수집 선곡", "M10": "시간 흐름",
    "M12": "범위 기능 축소 줄이기", "T03": "여백 상상", "T05": "덜어내기 삭제",
    "brief": "의뢰 질문", "signature": "핵심 장치 signature device",
    "briefing": "협업 전문가 디자이너 발주 briefing specialist",
    "launch": "출시 계획 론칭", "concept": "콘셉트 검증", "conventions": "관습 점검",
    "edit": "비평 퇴고 시안 수정", "taste": "미감 평가", "making": "발상 아이디어 제작 창작 기획",
    "delivery": "제작 인계 실행 앱 웹사이트 인쇄물",
    "language": "카피 편집 문구 과장 언어 검사 copy", "limits": "공공 안내문 금지 대기실 민원 접근성 안전 법률",
}
_WORDS = re.compile(r"mhj-(?:cl|ev|cx|src)-\d+|[a-z0-9]+|[가-힣]+|[^\W\d_]+")
_STOP = {"a", "an", "the", "for", "of", "with", "at", "by", "into", "and", "or", "is", "in", "to", "on",
         "as", "it", "this", "how", "i", "what", "do", "from", "about", "해", "줘", "주세요", "어떻게",
         "할까", "위한", "해줘", "있는", "싶어", "것", "어떤", "무엇", "그", "더", "잘", "왜"}
_ENDINGS = ("들에게서", "들에게", "들에", "으로는", "에서는", "에서", "으로", "에게", "이나", "까지",
            "부터", "처럼", "하고", "에도", "만", "과", "와", "의", "이", "가", "은", "는", "을", "를", "에", "로", "들")


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _words(text):
    return _WORDS.findall(normalize(text))


_VOCAB = set(ALIAS).union(_words(" ".join(HEADINGS.values())))


def _lemma(word):
    if word not in _VOCAB:
        for suffix in _ENDINGS:
            if word.endswith(suffix) and word[:-len(suffix)] in _VOCAB:
                word = word[:-len(suffix)]
                break
    return ALIAS.get(word, word)


def terms(text):
    return {_lemma(w) for w in _words(text) if w not in _STOP and (len(w) > 1 or w in _VOCAB)}


def domain_key(domain):
    key = normalize(domain)
    return ALIAS.get(key, key)


class Index:
    """Sparse postings built once. Never cache queries or count duplicate query terms."""
    def __init__(self, rows):
        self.postings = defaultdict(dict)
        self.identifiers = {}
        self.titles = {}
        for doc_id, title, labels, topics, body in rows:
            short = doc_id.split(":")[-1].lower()
            self.identifiers[doc_id.lower()] = doc_id
            if not doc_id.startswith("checklist:"):
                self.identifiers[short] = doc_id
            self.titles[doc_id] = normalize(title)
            # Note titles contain publisher names. A publisher's “channel” is weak evidence of topic.
            title_weight = 3 if doc_id.startswith("note:") else 11
            for value, weight in ((body, 1), (topics, 4), (title, title_weight), (labels, 10)):
                for token in terms(value):
                    self.postings[token][doc_id] = max(weight, self.postings[token].get(doc_id, 0))

    def ranked(self, query):
        key = normalize(query)
        if key in self.identifiers:
            return [self.identifiers[key]]
        scores = defaultdict(int)
        for token in terms(query):
            for doc_id, weight in self.postings.get(token, {}).items():
                scores[doc_id] += weight
        for doc_id in scores:
            if key == self.titles[doc_id]:
                scores[doc_id] += 30
            if doc_id.startswith(("principle:", "move:", "taste:", "checklist:")):
                scores[doc_id] += 2
        return sorted(scores, key=lambda k: (-scores[k], k))
