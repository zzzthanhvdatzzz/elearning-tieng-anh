"""upgrade_v4_content.py — Chuẩn hóa học liệu V4 cho 4 Unit (Lớp 8 U1–U2, Lớp 10 U1–U2).

Thực hiện một lần ở thời điểm biên soạn:
1. Khắc phục quy luật đáp án lặp (ABCDABCDAB / CDABCDABCD) trên toàn bộ 24 bài + PL-25,
   giữ nguyên tính đúng của khóa chấm và phân bố cân bằng A/B/C/D.
2. Tách kỹ năng ngữ âm (`phonetics`) khỏi từ vựng/nói trên các câu phát âm của L2.
3. Gắn 8 đề nói và viết biên soạn riêng cho 4 Unit (CHOT_PHAM_VI_4_UNIT.md §3) và metadata nguồn giáo viên.
4. Bổ sung 2 thành phần mới mỗi Unit: L7 (Phát âm & Ngữ âm — 8 câu tương tác) và
   L8 (Kiểm tra cuối Unit — 12 câu gồm MCQ, Điền từ, Đúng/Sai, Nối từ).
5. Gắn `source_key` ổn định cho toàn bộ 320 câu hỏi.
"""
from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "app" / "data" / "sgk_content.json"
LETTERS = ("A", "B", "C", "D")

CURATED_PROMPTS = {
    "U1": {
        "speaking": (
            "Invite a friend to try your favourite weekend activity. "
            "Explain what you need, when to meet and why your friend might enjoy it."
        ),
        "writing": (
            "Write a 60–80 word email to a friend. Describe a hobby, say how often you do it "
            "and invite your friend to join you this weekend."
        ),
        "teacher_note": "Đối chiếu 8-doc-hieu.docx & 8-tu-vung.docx Unit 1 (Leisure Time); rà lại lỗi chính tả trước khi giao.",
    },
    "U2": {
        "speaking": (
            "Compare a morning in a village with a morning in a city. "
            "Describe two differences and explain which place you prefer."
        ),
        "writing": (
            "Write 60–80 words about a real or imagined visit to a village. "
            "Describe one activity, compare it with life at home and say what you enjoyed."
        ),
        "teacher_note": "Đối chiếu 8-doc-hieu.docx & 8-tu-vung.docx Unit 2 (đã sửa lỗi chính tả 'enjoybale' → 'enjoyable').",
    },
    "10-U1": {
        "speaking": (
            "Suggest a fair way to share three household tasks during a busy week. "
            "Explain who could do each task and why."
        ),
        "writing": (
            "Write an 80–100 word email to an exchange student. "
            "Explain how your family normally shares chores and how your routine is changing this week."
        ),
        "teacher_note": "Đối chiếu 10-tu-vung.pdf trang 2–10 & 10-noi-unit-1-2.docx (Task 2 thẻ vai theo cặp tổ chức tại lớp).",
    },
    "10-U2": {
        "speaking": (
            "Choose one source of waste at school. Propose a change your class can make next week "
            "and explain how you will know if it works."
        ),
        "writing": (
            "Write an 80–100 word proposal for a greener classroom. Describe the problem, "
            "suggest two actions, assign responsibilities and explain how to measure progress."
        ),
        "teacher_note": "Đối chiếu 10-tu-vung.pdf trang 11–21 & 10-noi-unit-1-2.docx (Task 1 ghi âm cá nhân, Task 2 Card A/B thảo luận cặp tại lớp).",
    },
}

L2_PHONETICS_INDICES = {
    "U1-L2": {6, 7, 8, 9, 10},
    "U2-L2": {7, 8, 9, 10},
    "10-U1-L2": {6, 7, 8, 9, 10},
    "10-U2-L2": {6, 7, 8, 9, 10},
}


def _has_predictable_pattern(keys: list[str]) -> bool:
    joined = "".join(keys)
    for bad in ("ABCDABCD", "CDABCDAB", "BCDBCDBC", "DABCDABC", "AAA", "BBB", "CCC", "DDD"):
        if bad in joined:
            return True
    if len(keys) >= 8:
        counts = Counter(keys)
        if min(counts.get(k, 0) for k in LETTERS) == 0:
            return True
    return False


def _rebalance_mcq_list(questions: list[dict], seed_prefix: str) -> None:
    mcq_indices = [i for i, q in enumerate(questions) if q.get("qtype", "mcq") == "mcq"]
    if not mcq_indices:
        return
    # Snapshot original correct text before shuffling
    orig_correct = {}
    for i in mcq_indices:
        q = questions[i]
        idx = LETTERS.index(q["correct_key"].upper())
        orig_correct[i] = (list(q["options"]), q["options"][idx])

    for attempt in range(500):
        rng = random.Random(f"{seed_prefix}::v4::{attempt}")
        trial_opts = {}
        trial_keys = []
        for i in mcq_indices:
            opts, ans_text = orig_correct[i]
            perm = list(opts)
            rng.shuffle(perm)
            new_key = LETTERS[perm.index(ans_text)]
            trial_opts[i] = (perm, new_key)
            trial_keys.append(new_key)
        if not _has_predictable_pattern(trial_keys):
            for i, (perm, new_key) in trial_opts.items():
                questions[i]["options"] = perm
                questions[i]["correct_key"] = new_key
            return
    raise RuntimeError(f"Could not find balanced non-predictable permutation for {seed_prefix}")


def _new_components_for_unit(unit_code: str) -> list[dict]:
    if unit_code == "U1":
        return [
            {
                "code": "U1-L7",
                "title": "Pronunciation & Phonetics — Vowel Sounds /ʊ/ and /uː/",
                "skill": "phonetics",
                "order_no": 7,
                "duration_min": 8,
                "review_status": "approved",
                "is_unit_test": False,
                "audio_url": "/static/audio/g8-u1-track02.mp3",
                "transcript": "cook · group · push · June · school · would · woman · move",
                "source_meta": {"source": "Global Success 8 Unit 1 Phonetics", "version": "V4.0", "reviewer": "Nhóm biên soạn V4"},
                "content": {
                    "objectives": [
                        "Phân biệt nguyên âm ngắn /ʊ/ và nguyên âm dài /uː/ trong từ vựng chủ đề sở thích.",
                        "Nhận biết phần gạch chân [oo], [u], [ou] phát âm khác biệt (không tính vào điểm nói ghi âm).",
                    ],
                    "vocab": [
                        {"word": "cook /kʊk/", "vi": "nguyên âm ngắn /ʊ/"},
                        {"word": "food /fuːd/", "vi": "nguyên âm dài /uː/"},
                        {"word": "push /pʊʃ/", "vi": "nguyên âm ngắn /ʊ/"},
                        {"word": "June /dʒuːn/", "vi": "nguyên âm dài /uː/"},
                    ],
                    "grammar": "Phân biệt /ʊ/ (c[oo]k, g[oo]d, p[u]sh, w[ou]ld) với /uː/ (f[oo]d, sch[oo]l, gr[ou]p, J[u]ne).",
                    "minutes": 8,
                    "writing_prompt": CURATED_PROMPTS["U1"]["writing"],
                    "speaking_prompt": CURATED_PROMPTS["U1"]["speaking"],
                },
                "questions": [
                    {
                        "source_key": "U1-L7-Q01", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Find the word whose underlined part is pronounced differently: c[oo]k, g[oo]d, f[oo]tball, f[oo]d.",
                        "options": ["c[oo]k", "g[oo]d", "f[oo]tball", "f[oo]d"],
                        "correct_key": "D",
                        "explanation": "'food' phát âm /uː/, trong khi 'cook', 'good', 'football' phát âm /ʊ/.",
                        "source_ref": "U1 Phonetics /ʊ/ vs /uː/",
                    },
                    {
                        "source_key": "U1-L7-Q02", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Choose the word whose underlined part has the short vowel /ʊ/.",
                        "options": ["gr[ou]p", "w[ou]ld", "s[ou]p", "y[ou]th"],
                        "correct_key": "B",
                        "explanation": "'would' (/wʊd/) có nguyên âm ngắn /ʊ/; 'group', 'soup', 'youth' có âm dài /uː/.",
                        "source_ref": "U1 Phonetics /ʊ/ vs /uː/",
                    },
                    {
                        "source_key": "U1-L7-Q03", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Find the word whose underlined part is pronounced differently from the others.",
                        "options": ["sch[oo]l", "cart[oo]n", "p[oo]l", "w[oo]l"],
                        "correct_key": "D",
                        "explanation": "'wool' (/wʊl/) phát âm /ʊ/; 'school', 'cartoon', 'pool' phát âm /uː/.",
                        "source_ref": "U1 Phonetics /ʊ/ vs /uː/",
                    },
                    {
                        "source_key": "U1-L7-Q04", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Which word has the long vowel /uː/ in the underlined letters?",
                        "options": ["p[u]sh", "p[u]dding", "J[u]ne", "s[u]gar"],
                        "correct_key": "C",
                        "explanation": "'June' (/dʒuːn/) có âm dài /uː/; 'push', 'pudding', 'sugar' có âm ngắn /ʊ/.",
                        "source_ref": "U1 Phonetics /ʊ/ vs /uː/",
                    },
                    {
                        "source_key": "U1-L7-Q05", "qtype": "true_false", "skill": "phonetics",
                        "prompt": "True or False: The words 'book' and 'cook' share the same vowel sound /ʊ/.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — cả 'book' (/bʊk/) và 'cook' (/kʊk/) đều mang nguyên âm ngắn /ʊ/.",
                        "source_ref": "U1 Phonetics T/F",
                    },
                    {
                        "source_key": "U1-L7-Q06", "qtype": "true_false", "skill": "phonetics",
                        "prompt": "True or False: The underlined vowel in 'move' is the short sound /ʊ/.",
                        "options": ["True", "False"],
                        "correct_key": "F",
                        "explanation": "Sai — 'move' (/muːv/) phát âm nguyên âm dài /uː/, không phải /ʊ/.",
                        "source_ref": "U1 Phonetics T/F",
                    },
                    {
                        "source_key": "U1-L7-Q07", "qtype": "fill_blank", "skill": "phonetics",
                        "prompt": "Type the word from (book / spoon / wood) that contains the long vowel /uː/.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["spoon"]},
                        "explanation": "'spoon' (/spuːn/) có nguyên âm dài /uː/; 'book' và 'wood' có âm ngắn /ʊ/.",
                        "source_ref": "U1 Phonetics Fill",
                    },
                    {
                        "source_key": "U1-L7-Q08", "qtype": "fill_blank", "skill": "phonetics",
                        "prompt": "Type the word from (school / sugar / cool) that contains the short vowel /ʊ/.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["sugar"]},
                        "explanation": "'sugar' (/ˈʃʊɡə(r)/) phát âm /ʊ/; 'school' và 'cool' phát âm /uː/.",
                        "source_ref": "U1 Phonetics Fill",
                    },
                ],
            },
            {
                "code": "U1-L8",
                "title": "Unit 1 Test — Leisure Time Review",
                "skill": "mixed",
                "order_no": 8,
                "duration_min": 15,
                "review_status": "approved",
                "is_unit_test": True,
                "audio_url": None,
                "transcript": None,
                "source_meta": {"source": "8-doc-hieu.docx + 8-tu-vung.docx Unit 1 (V4 curated)", "version": "V4.0", "reviewer": "Nhóm biên soạn V4"},
                "content": {
                    "objectives": [
                        "Tổng hợp kiểm tra cuối Unit 1: từ vựng sở thích, ngữ pháp động từ chỉ sự yêu thích, ngữ âm /ʊ/-/uː/ và đọc hiểu.",
                        "Làm quen đầy đủ 4 dạng bài chấm tự động: trắc nghiệm, điền từ, đúng/sai và nối từ.",
                    ],
                    "vocab": [
                        {"word": "origami", "vi": "nghệ thuật gấp giấy Nhật Bản"},
                        {"word": "do DIY", "vi": "tự làm đồ thủ công"},
                        {"word": "stay in shape", "vi": "giữ gìn vóc dáng"},
                        {"word": "message friends", "vi": "nhắn tin cho bạn bè"},
                    ],
                    "grammar": "Ôn tập: be fond of / keen on / crazy about + V-ing; detest / fancy / adore + V-ing.",
                    "reading": (
                        "Lily loves doing DIY in her free time. Last Saturday she received a craft kit with colourful "
                        "origami paper and made paper animals and a handmade bracelet for her friend Max. Max prefers "
                        "outdoor activities and enjoys cycling in the park to stay in shape. On Sunday afternoon they "
                        "met at the local park, exchanged gifts and solved a puzzle together before going home."
                    ),
                    "minutes": 15,
                    "writing_prompt": CURATED_PROMPTS["U1"]["writing"],
                    "speaking_prompt": CURATED_PROMPTS["U1"]["speaking"],
                },
                "questions": [
                    {
                        "source_key": "U1-L8-Q01", "qtype": "mcq", "skill": "vocab",
                        "prompt": "My brother is ______ on playing badminton with his classmates after school.",
                        "options": ["fond", "keen", "crazy", "interested"],
                        "correct_key": "B",
                        "explanation": "Cụm cố định: 'be keen on + V-ing' (say mê làm gì).",
                        "source_ref": "8-tu-vung.docx U1",
                    },
                    {
                        "source_key": "U1-L8-Q02", "qtype": "mcq", "skill": "grammar",
                        "prompt": "Tom detests ______ long hours in front of a screen when the weather is sunny.",
                        "options": ["spend", "to spend", "spending", "spent"],
                        "correct_key": "C",
                        "explanation": "Sau 'detest' (ghét cay ghét đắng) chỉ dùng V-ing.",
                        "source_ref": "U1 Grammar",
                    },
                    {
                        "source_key": "U1-L8-Q03", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Choose the word whose underlined part is pronounced differently: l[oo]k, g[oo]d, c[oo]k, sp[oo]n.",
                        "options": ["l[oo]k", "g[oo]d", "c[oo]k", "sp[oo]n"],
                        "correct_key": "D",
                        "explanation": "'spoon' có âm dài /uː/; ba từ còn lại có âm ngắn /ʊ/.",
                        "source_ref": "U1 Phonetics",
                    },
                    {
                        "source_key": "U1-L8-Q04", "qtype": "mcq", "skill": "reading",
                        "prompt": "According to the passage, why does Max enjoy cycling in the park?",
                        "options": ["To make paper animals", "To buy a craft kit", "To stay in shape", "To sell bracelets"],
                        "correct_key": "C",
                        "explanation": "Đoạn văn nêu: 'Max prefers outdoor activities and enjoys cycling in the park to stay in shape.'",
                        "source_ref": "8-doc-hieu.docx U1",
                    },
                    {
                        "source_key": "U1-L8-Q05", "qtype": "fill_blank", "skill": "vocab",
                        "prompt": "Complete the phrase: She loves doing ______ (three letters, capitalised or lowercase) to make handmade gifts.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["diy", "d.i.y"]},
                        "explanation": "'do DIY' (Do It Yourself) nghĩa là tự tay làm đồ thủ công.",
                        "source_ref": "8-tu-vung.docx U1",
                    },
                    {
                        "source_key": "U1-L8-Q06", "qtype": "fill_blank", "skill": "grammar",
                        "prompt": "Fill in the correct form of the verb in brackets: My sister fancies ______ (fold) paper into origami cranes.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["folding"]},
                        "explanation": "Cấu trúc 'fancy + V-ing' → 'folding'.",
                        "source_ref": "U1 Grammar",
                    },
                    {
                        "source_key": "U1-L8-Q07", "qtype": "fill_blank", "skill": "vocab",
                        "prompt": "Fill in one preposition: Are you interested ______ joining our school judo club?",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["in"]},
                        "explanation": "Cụm cố định: 'be interested in + V-ing/N'.",
                        "source_ref": "8-tu-vung.docx U1",
                    },
                    {
                        "source_key": "U1-L8-Q08", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: Lily received a craft kit with origami paper last Saturday.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — câu thứ hai nêu rõ: 'Last Saturday she received a craft kit with colourful origami paper.'",
                        "source_ref": "8-doc-hieu.docx U1",
                    },
                    {
                        "source_key": "U1-L8-Q09", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: Max dislikes outdoor activities and prefers staying indoors.",
                        "options": ["True", "False"],
                        "correct_key": "F",
                        "explanation": "Sai — bài đọc nói 'Max prefers outdoor activities and enjoys cycling in the park.'",
                        "source_ref": "8-doc-hieu.docx U1",
                    },
                    {
                        "source_key": "U1-L8-Q10", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: Lily and Max solved a puzzle together at the park on Sunday afternoon.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — câu cuối nêu hai bạn gặp ở công viên chiều Chủ nhật và cùng giải xếp hình.",
                        "source_ref": "8-doc-hieu.docx U1",
                    },
                    {
                        "source_key": "U1-L8-Q11", "qtype": "matching", "skill": "vocab",
                        "prompt": "Match each leisure phrase with its English meaning.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {
                            "pairs": [
                                ["do DIY", "make or repair things yourself at home"],
                                ["hang out", "spend relaxing time with friends"],
                                ["do puzzles", "solve word or jigsaw games for fun"],
                                ["stay in shape", "keep your body healthy and fit"],
                            ]
                        },
                        "explanation": "Nối đúng cụm từ hoạt động giải trí với nghĩa tiếng Anh tương ứng trong Unit 1.",
                        "source_ref": "8-tu-vung.docx U1",
                    },
                    {
                        "source_key": "U1-L8-Q12", "qtype": "matching", "skill": "grammar",
                        "prompt": "Match each preference expression with the preposition or pattern it takes.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {
                            "pairs": [
                                ["be fond", "of + V-ing"],
                                ["be keen", "on + V-ing"],
                                ["be crazy", "about + V-ing"],
                                ["be interested", "in + V-ing"],
                            ]
                        },
                        "explanation": "Bốn cụm tính từ chỉ sở thích đi với giới từ cố định: fond of, keen on, crazy about, interested in.",
                        "source_ref": "U1 Grammar",
                    },
                ],
            },
        ]

    if unit_code == "U2":
        return [
            {
                "code": "U2-L7",
                "title": "Pronunciation & Phonetics — Vowel Sounds /ə/ and /ɪ/",
                "skill": "phonetics",
                "order_no": 7,
                "duration_min": 8,
                "review_status": "approved",
                "is_unit_test": False,
                "audio_url": "/static/audio/g8-u2-track08.mp3",
                "transcript": "activity · hospitable · garden · picturesque · collect · pick · village · harvest · busy · cottage",
                "source_meta": {"source": "Global Success 8 Unit 2 Phonetics", "version": "V4.0", "reviewer": "Nhóm biên soạn V4"},
                "content": {
                    "objectives": [
                        "Phân biệt âm schwa /ə/ (không nhấn trọng âm) và âm ngắn /ɪ/ trong từ vựng nông thôn.",
                        "Đánh dấu rõ âm tiết cần nhận biết; tách biệt điểm ngữ âm khỏi điểm bài nói.",
                    ],
                    "vocab": [
                        {"word": "village /ˈvɪlɪdʒ/", "vi": "nguyên âm /ɪ/"},
                        {"word": "garden /ˈɡɑːdn/ hoặc /ˈɡɑːdən/", "vi": "âm không nhấn /ə/"},
                        {"word": "collect /kəˈlekt/", "vi": "âm tiết đầu /ə/"},
                        {"word": "pick /pɪk/", "vi": "nguyên âm /ɪ/"},
                    ],
                    "grammar": "Âm /ə/ xuất hiện ở âm tiết không nhấn (c[o]llect, gard[e]n, hospit[a]ble); âm /ɪ/ ở p[i]ck, v[i]llage, b[u]sy.",
                    "minutes": 8,
                    "writing_prompt": CURATED_PROMPTS["U2"]["writing"],
                    "speaking_prompt": CURATED_PROMPTS["U2"]["speaking"],
                },
                "questions": [
                    {
                        "source_key": "U2-L7-Q01", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Find the word whose underlined part has the vowel sound /ɪ/.",
                        "options": ["c[o]llect", "p[i]ck", "gard[e]n", "hospit[a]ble"],
                        "correct_key": "B",
                        "explanation": "'pick' (/pɪk/) có âm /ɪ/; các phần gạch chân còn lại là âm schwa /ə/.",
                        "source_ref": "U2 Phonetics /ə/ vs /ɪ/",
                    },
                    {
                        "source_key": "U2-L7-Q02", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Which word has the schwa sound /ə/ in the underlined syllable?",
                        "options": ["v[i]llage", "m[i]lk", "c[o]mbine", "f[i]sh"],
                        "correct_key": "C",
                        "explanation": "Trong động từ 'combine' (/kəmˈbaɪn/), âm tiết đầu không nhấn phát âm /ə/.",
                        "source_ref": "U2 Phonetics /ə/ vs /ɪ/",
                    },
                    {
                        "source_key": "U2-L7-Q03", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Choose the word whose underlined letter is pronounced /ɪ/.",
                        "options": ["b[u]sy", "p[a]sta", "harv[e]ster", "s[u]rround"],
                        "correct_key": "A",
                        "explanation": "'busy' (/ˈbɪzi/) có chữ 'u' phát âm là /ɪ/.",
                        "source_ref": "U2 Phonetics /ə/ vs /ɪ/",
                    },
                    {
                        "source_key": "U2-L7-Q04", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Find the word whose underlined part is pronounced differently: p[i]cturesque, v[i]llage, r[i]ver, s[u]rround.",
                        "options": ["p[i]cturesque", "v[i]llage", "r[i]ver", "s[u]rround"],
                        "correct_key": "D",
                        "explanation": "'surround' (/səˈraʊnd/) bắt đầu bằng âm /ə/; ba từ còn lại có âm /ɪ/.",
                        "source_ref": "U2 Phonetics /ə/ vs /ɪ/",
                    },
                    {
                        "source_key": "U2-L7-Q05", "qtype": "true_false", "skill": "phonetics",
                        "prompt": "True or False: The second syllable of 'village' contains the vowel sound /ɪ/.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — 'village' phiên âm /ˈvɪlɪdʒ/, âm tiết thứ hai có âm /ɪ/.",
                        "source_ref": "U2 Phonetics T/F",
                    },
                    {
                        "source_key": "U2-L7-Q06", "qtype": "true_false", "skill": "phonetics",
                        "prompt": "True or False: The first syllable of 'collect' is stressed and pronounced /ɪ/.",
                        "options": ["True", "False"],
                        "correct_key": "F",
                        "explanation": "Sai — 'collect' (/kəˈlekt/) nhấn âm tiết thứ hai, âm tiết đầu là âm /ə/.",
                        "source_ref": "U2 Phonetics T/F",
                    },
                    {
                        "source_key": "U2-L7-Q07", "qtype": "fill_blank", "skill": "phonetics",
                        "prompt": "Type the word from (milk / banana / about) that contains the vowel sound /ɪ/.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["milk"]},
                        "explanation": "'milk' (/mɪlk/) có âm /ɪ/; 'banana' và 'about' có âm không nhấn /ə/.",
                        "source_ref": "U2 Phonetics Fill",
                    },
                    {
                        "source_key": "U2-L7-Q08", "qtype": "fill_blank", "skill": "phonetics",
                        "prompt": "Type the word from (pick / hill / collect) whose first syllable has the schwa sound /ə/.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["collect"]},
                        "explanation": "'collect' (/kəˈlekt/) mở đầu bằng âm /ə/.",
                        "source_ref": "U2 Phonetics Fill",
                    },
                ],
            },
            {
                "code": "U2-L8",
                "title": "Unit 2 Test — Life in the Countryside Review",
                "skill": "mixed",
                "order_no": 8,
                "duration_min": 15,
                "review_status": "approved",
                "is_unit_test": True,
                "audio_url": None,
                "transcript": None,
                "source_meta": {"source": "8-doc-hieu.docx + 8-tu-vung.docx Unit 2 (V4 curated, typo fixed)", "version": "V4.0", "reviewer": "Nhóm biên soạn V4"},
                "content": {
                    "objectives": [
                        "Tổng hợp kiểm tra cuối Unit 2: từ vựng đời sống nông thôn, so sánh hơn của trạng từ, ngữ âm /ə/-/ɪ/ và đọc hiểu.",
                    ],
                    "vocab": [
                        {"word": "combine harvester", "vi": "máy gặt đập liên hợp"},
                        {"word": "paddy field", "vi": "cánh đồng lúa"},
                        {"word": "orchard", "vi": "vườn cây ăn quả"},
                        {"word": "hospitable", "vi": "mến khách"},
                    ],
                    "grammar": "So sánh hơn của trạng từ: fast → faster, carefully → more carefully, well → better, early → earlier.",
                    "reading": (
                        "In a picturesque village near the river, farmers wake up earlier than city workers to look after "
                        "their orchards and vast paddy fields. At harvest time they use a combine harvester to collect "
                        "ripe rice much faster than before. In the afternoon, children help herd cattle along the grassy "
                        "banks while a small ferry carries goods across the river. Visitors always find the villagers "
                        "warm and hospitable."
                    ),
                    "minutes": 15,
                    "writing_prompt": CURATED_PROMPTS["U2"]["writing"],
                    "speaking_prompt": CURATED_PROMPTS["U2"]["speaking"],
                },
                "questions": [
                    {
                        "source_key": "U2-L8-Q01", "qtype": "mcq", "skill": "vocab",
                        "prompt": "We had a very ______ summer holiday staying with our grandparents in the village.",
                        "options": ["enjoyable", "crowded", "polluted", "stressful"],
                        "correct_key": "A",
                        "explanation": "'enjoyable' (thú vị, đáng nhớ — đã rà chuẩn chính tả từ nguồn đối chiếu Unit 2).",
                        "source_ref": "8-tu-vung.docx U2 (typo fixed)",
                    },
                    {
                        "source_key": "U2-L8-Q02", "qtype": "mcq", "skill": "grammar",
                        "prompt": "With a combine harvester, farmers can harvest rice ______ than by hand.",
                        "options": ["more quick", "much faster", "fastest", "more fastly"],
                        "correct_key": "B",
                        "explanation": "Trạng từ ngắn 'fast' chuyển sang so sánh hơn là 'faster' (nhấn mạnh bằng 'much faster').",
                        "source_ref": "U2 Grammar",
                    },
                    {
                        "source_key": "U2-L8-Q03", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Which word has the vowel sound /ɪ/ in the underlined letter?",
                        "options": ["c[o]llect", "h[o]spitable", "v[i]llage", "s[u]rround"],
                        "correct_key": "C",
                        "explanation": "'village' có âm /ɪ/ ở âm tiết nhấn đầu tiên.",
                        "source_ref": "U2 Phonetics",
                    },
                    {
                        "source_key": "U2-L8-Q04", "qtype": "mcq", "skill": "reading",
                        "prompt": "According to the passage, what carries goods across the river?",
                        "options": ["A combine harvester", "A small ferry", "A tractor", "A wooden cart"],
                        "correct_key": "B",
                        "explanation": "Bài đọc nêu: 'a small ferry carries goods across the river.'",
                        "source_ref": "8-doc-hieu.docx U2",
                    },
                    {
                        "source_key": "U2-L8-Q05", "qtype": "fill_blank", "skill": "grammar",
                        "prompt": "Write the comparative adverb of 'well': Nam plays the flute ______ than he did last year.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["better"]},
                        "explanation": "Trạng từ bất quy tắc: 'well' → 'better'.",
                        "source_ref": "U2 Grammar",
                    },
                    {
                        "source_key": "U2-L8-Q06", "qtype": "fill_blank", "skill": "grammar",
                        "prompt": "Write the comparative form of 'carefully': People drive ______ on narrow village lanes.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["more carefully"]},
                        "explanation": "Trạng từ dài kết thúc bằng -ly dùng 'more + adv': 'more carefully'.",
                        "source_ref": "U2 Grammar",
                    },
                    {
                        "source_key": "U2-L8-Q07", "qtype": "fill_blank", "skill": "vocab",
                        "prompt": "Complete the word: A large area of land planted with fruit trees is called an ______.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["orchard"]},
                        "explanation": "'orchard' = vườn cây ăn quả.",
                        "source_ref": "8-doc-hieu.docx U2",
                    },
                    {
                        "source_key": "U2-L8-Q08", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: Farmers in the village wake up earlier than city workers.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — câu đầu nêu 'farmers wake up earlier than city workers.'",
                        "source_ref": "8-doc-hieu.docx U2",
                    },
                    {
                        "source_key": "U2-L8-Q09", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: Using a combine harvester makes harvesting rice slower than before.",
                        "options": ["True", "False"],
                        "correct_key": "F",
                        "explanation": "Sai — bài đọc nói máy gặt đập liên hợp giúp thu hoạch nhanh hơn nhiều ('much faster than before').",
                        "source_ref": "8-doc-hieu.docx U2",
                    },
                    {
                        "source_key": "U2-L8-Q10", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: Visitors consider the villagers warm and hospitable.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — câu cuối nêu 'Visitors always find the villagers warm and hospitable.'",
                        "source_ref": "8-doc-hieu.docx U2",
                    },
                    {
                        "source_key": "U2-L8-Q11", "qtype": "matching", "skill": "vocab",
                        "prompt": "Match each countryside word with its English definition.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {
                            "pairs": [
                                ["paddy field", "a flooded field used for growing rice"],
                                ["orchard", "a piece of land where fruit trees are grown"],
                                ["hospitable", "friendly and welcoming to guests"],
                                ["picturesque", "visually charming like a painting"],
                            ]
                        },
                        "explanation": "Nối đúng 4 từ vựng trọng tâm Unit 2 với định nghĩa tiếng Anh.",
                        "source_ref": "8-doc-hieu.docx U2",
                    },
                    {
                        "source_key": "U2-L8-Q12", "qtype": "matching", "skill": "vocab",
                        "prompt": "Match each farm verb with the suitable noun phrase.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {
                            "pairs": [
                                ["herd", "cattle in the pasture"],
                                ["pick", "ripe fruit in the orchard"],
                                ["harvest", "rice with a combine harvester"],
                                ["unload", "rice bags onto the yard"],
                            ]
                        },
                        "explanation": "Các cụm động từ quen thuộc về hoạt động nông thôn trong Unit 2.",
                        "source_ref": "8-tu-vung.docx U2",
                    },
                ],
            },
        ]

    if unit_code == "10-U1":
        return [
            {
                "code": "10-U1-L7",
                "title": "Pronunciation & Phonetics — Clusters /br/, /kr/, /tr/ & Stress",
                "skill": "phonetics",
                "order_no": 7,
                "duration_min": 8,
                "review_status": "approved",
                "is_unit_test": False,
                "audio_url": "/static/audio/g10-u1-track03.mp3",
                "transcript": "/br/: breadwinner, breakfast, brown · /kr/: crash, crane, cream · /tr/: track, tree, train",
                "source_meta": {"source": "10-tu-vung.pdf Unit 1 Ex I-III (pages 3-4)", "version": "V4.0", "reviewer": "Nhóm biên soạn V4"},
                "content": {
                    "objectives": [
                        "Nhận diện cụm phụ âm /br/, /kr/, /tr/, âm gạch chân và trọng âm từ chủ đề Family Life.",
                        "Tách riêng chỉ số ngữ âm (phonetics) khỏi điểm nói (speaking).",
                    ],
                    "vocab": [
                        {"word": "breadwinner /ˈbredwɪnə(r)/", "vi": "cụm /br/"},
                        {"word": "crane /kreɪn/", "vi": "cụm /kr/"},
                        {"word": "trash /træʃ/", "vi": "cụm /tr/"},
                        {"word": "routine /ruːˈtiːn/", "vi": "trọng âm âm tiết 2"},
                    ],
                    "grammar": "Phân biệt cụm đầu /br/ (breakfast, brown), /kr/ (cream, crazy, crash), /tr/ (tree, train, trousers) và trọng âm từ 2–3 âm tiết.",
                    "minutes": 8,
                    "writing_prompt": CURATED_PROMPTS["10-U1"]["writing"],
                    "speaking_prompt": CURATED_PROMPTS["10-U1"]["speaking"],
                },
                "questions": [
                    {
                        "source_key": "10-U1-L7-Q01", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Find the word whose underlined part is pronounced differently: [ch]ore, [ch]ildren, [Ch]ristmas, [ch]ampion.",
                        "options": ["[ch]ore", "[ch]ildren", "[Ch]ristmas", "[ch]ampion"],
                        "correct_key": "C",
                        "explanation": "'Christmas' phát âm /k/; 'chore', 'children', 'champion' phát âm /tʃ/ (10-tu-vung.pdf trang 3).",
                        "source_ref": "10-tu-vung.pdf p.3 Ex I.10",
                    },
                    {
                        "source_key": "10-U1-L7-Q02", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Choose the word that has a different stress pattern: equally, family, important, benefit.",
                        "options": ["equally", "family", "important", "benefit"],
                        "correct_key": "C",
                        "explanation": "'important' (/ɪmˈpɔːtnt/) nhấn âm tiết 2; ba từ còn lại nhấn âm tiết 1.",
                        "source_ref": "10-tu-vung.pdf p.3 Ex II.1",
                    },
                    {
                        "source_key": "10-U1-L7-Q03", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Choose the word that has a different stress pattern: busy, routine, later, English.",
                        "options": ["busy", "routine", "later", "English"],
                        "correct_key": "B",
                        "explanation": "'routine' (/ruːˈtiːn/) nhấn âm tiết 2; 'busy', 'later', 'English' nhấn âm tiết 1.",
                        "source_ref": "10-tu-vung.pdf p.4 Ex II.2",
                    },
                    {
                        "source_key": "10-U1-L7-Q04", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Find the word whose underlined ending is pronounced differently: exam[s], sister[s], cleaner[s], attract[s].",
                        "options": ["exam[s]", "sister[s]", "cleaner[s]", "attract[s]"],
                        "correct_key": "D",
                        "explanation": "'attracts' kết thúc bằng phụ âm vô thanh /t/ nên -s phát âm /s/; ba từ còn lại phát âm /z/.",
                        "source_ref": "10-tu-vung.pdf p.3 Ex I.5",
                    },
                    {
                        "source_key": "10-U1-L7-Q05", "qtype": "true_false", "skill": "phonetics",
                        "prompt": "True or False: Both 'crayon' and 'control' contain the consonant cluster /kr/.",
                        "options": ["True", "False"],
                        "correct_key": "F",
                        "explanation": "Sai — 'crayon' có /kr/, còn 'control' (/kənˈtrəʊl/) chứa cụm /tr/ ở âm tiết thứ hai.",
                        "source_ref": "10-tu-vung.pdf p.4 Ex III",
                    },
                    {
                        "source_key": "10-U1-L7-Q06", "qtype": "true_false", "skill": "phonetics",
                        "prompt": "True or False: The words 'breakfast', 'brother' and 'breadwinner' all start with /br/.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — cả ba từ đều mở đầu bằng cụm phụ âm /br/.",
                        "source_ref": "10-tu-vung.pdf p.4 Ex III",
                    },
                    {
                        "source_key": "10-U1-L7-Q07", "qtype": "fill_blank", "skill": "phonetics",
                        "prompt": "Type the word from (trousers / brick / cream) that starts with the consonant cluster /tr/.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["trousers"]},
                        "explanation": "'trousers' bắt đầu bằng /tr/; 'brick' là /br/ và 'cream' là /kr/.",
                        "source_ref": "10-tu-vung.pdf p.4 Ex III",
                    },
                    {
                        "source_key": "10-U1-L7-Q08", "qtype": "fill_blank", "skill": "phonetics",
                        "prompt": "Type the word from (value / support / moment) whose main stress falls on the SECOND syllable.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["support"]},
                        "explanation": "'support' (/səˈpɔːt/) nhấn âm tiết 2; 'value' và 'moment' nhấn âm tiết 1.",
                        "source_ref": "10-tu-vung.pdf p.4 Ex II.5",
                    },
                ],
            },
            {
                "code": "10-U1-L8",
                "title": "Unit 1 Test — Family Life Review",
                "skill": "mixed",
                "order_no": 8,
                "duration_min": 15,
                "review_status": "approved",
                "is_unit_test": True,
                "audio_url": None,
                "transcript": None,
                "source_meta": {"source": "10-tu-vung.pdf Unit 1 Ex VI-XII (pages 6-10, V4 curated)", "version": "V4.0", "reviewer": "Nhóm biên soạn V4"},
                "content": {
                    "objectives": [
                        "Tổng hợp kiểm tra cuối Unit 1 lớp 10: từ vựng việc nhà, Hiện tại đơn & Hiện tại tiếp diễn, ngữ âm /br/-/kr/-/tr/ và đọc hiểu.",
                    ],
                    "vocab": [
                        {"word": "breadwinner", "vi": "trụ cột gia đình"},
                        {"word": "homemaker", "vi": "người nội trợ"},
                        {"word": "strengthen family bonds", "vi": "củng cố sự gắn kết gia đình"},
                        {"word": "take responsibility", "vi": "nhận trách nhiệm"},
                    ],
                    "grammar": "Hiện tại đơn (thói quen, lịch trình) đối lập Hiện tại tiếp diễn (hành động đang diễn ra / thay đổi tạm thời tuần này).",
                    "reading": (
                        "In Minh's family, everyone divides the household chores equally. Usually, Minh's father works "
                        "as the main breadwinner and does the heavy lifting, while his mother prepares dinner and manages "
                        "the groceries. This week, however, his mother is attending a training course in Da Nang, so Minh "
                        "and his father are cooking meals together every evening. Sharing chores helps Minh learn useful "
                        "life skills and strengthens their family bond."
                    ),
                    "minutes": 15,
                    "writing_prompt": CURATED_PROMPTS["10-U1"]["writing"],
                    "speaking_prompt": CURATED_PROMPTS["10-U1"]["speaking"],
                },
                "questions": [
                    {
                        "source_key": "10-U1-L8-Q01", "qtype": "mcq", "skill": "vocab",
                        "prompt": "Husbands and wives should ______ the household chores equally in the family.",
                        "options": ["divide", "make", "take", "earn"],
                        "correct_key": "A",
                        "explanation": "Cụm từ chuẩn: 'divide the household chores equally' (phân chia việc nhà công bằng).",
                        "source_ref": "10-tu-vung.pdf p.8 Ex X.5",
                    },
                    {
                        "source_key": "10-U1-L8-Q02", "qtype": "mcq", "skill": "grammar",
                        "prompt": "Jane can't do the cooking tonight because she ______ for her exams at the moment.",
                        "options": ["studies", "is studying", "studied", "study"],
                        "correct_key": "B",
                        "explanation": "Dấu hiệu 'at the moment' dùng thì Hiện tại tiếp diễn: 'is studying'.",
                        "source_ref": "10-tu-vung.pdf p.6 Ex VII.1",
                    },
                    {
                        "source_key": "10-U1-L8-Q03", "qtype": "mcq", "skill": "phonetics",
                        "prompt": "Find the word whose underlined part is pronounced differently: r[u]bbish, f[u]nny, h[u]ngry, c[u]cumber.",
                        "options": ["r[u]bbish", "f[u]nny", "h[u]ngry", "c[u]cumber"],
                        "correct_key": "D",
                        "explanation": "'cucumber' (/ˈkjuːkʌmbə/) có chữ 'u' đầu phát âm /juː/; ba từ còn lại phát âm /ʌ/.",
                        "source_ref": "10-tu-vung.pdf p.3 Ex I.9",
                    },
                    {
                        "source_key": "10-U1-L8-Q04", "qtype": "mcq", "skill": "reading",
                        "prompt": "Why are Minh and his father cooking meals together this week?",
                        "options": [
                            "His mother is attending a training course in Da Nang",
                            "Minh has finished his school exams",
                            "His father stopped working as the breadwinner",
                            "They are hosting an exchange student",
                        ],
                        "correct_key": "A",
                        "explanation": "Đoạn văn nêu rõ: 'his mother is attending a training course in Da Nang, so Minh and his father are cooking meals together.'",
                        "source_ref": "10-U1 Reading",
                    },
                    {
                        "source_key": "10-U1-L8-Q05", "qtype": "fill_blank", "skill": "vocab",
                        "prompt": "Complete the sentence with one word: Although Jack is the ______ (person who earns money for the family), he still helps with housework.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["breadwinner"]},
                        "explanation": "'breadwinner' = trụ cột kiếm tiền cho gia đình (10-tu-vung.pdf trang 9 Ex XI.1).",
                        "source_ref": "10-tu-vung.pdf p.9 Ex XI.1",
                    },
                    {
                        "source_key": "10-U1-L8-Q06", "qtype": "fill_blank", "skill": "vocab",
                        "prompt": "Complete the verb: Doing housework together helps ______ (verb from STRONG) family bonds.",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["strengthen"]},
                        "explanation": "Động từ của 'strong' là 'strengthen' (củng cố, tăng cường — 10-tu-vung.pdf trang 10 Ex XII.4).",
                        "source_ref": "10-tu-vung.pdf p.10 Ex XII.4",
                    },
                    {
                        "source_key": "10-U1-L8-Q07", "qtype": "fill_blank", "skill": "grammar",
                        "prompt": "Fill in the correct verb: Can she ______ the laundry while I prepare dinner tonight?",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {"accepted": ["do"]},
                        "explanation": "Cụm cố định: 'do the laundry' (giặt quần áo — 10-tu-vung.pdf trang 8–9 Ex X.8).",
                        "source_ref": "10-tu-vung.pdf p.8-9 Ex X.8",
                    },
                    {
                        "source_key": "10-U1-L8-Q08", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: In Minh's family, only his mother is responsible for all household chores.",
                        "options": ["True", "False"],
                        "correct_key": "F",
                        "explanation": "Sai — câu đầu nêu rõ mọi người phân chia việc nhà công bằng ('divides the household chores equally').",
                        "source_ref": "10-U1 Reading",
                    },
                    {
                        "source_key": "10-U1-L8-Q09", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: Normally, Minh's father does the heavy lifting in the house.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — đoạn văn nêu 'Minh's father works as the main breadwinner and does the heavy lifting.'",
                        "source_ref": "10-U1 Reading",
                    },
                    {
                        "source_key": "10-U1-L8-Q10", "qtype": "true_false", "skill": "reading",
                        "prompt": "True or False: Sharing chores helps Minh develop life skills and strengthen family bonds.",
                        "options": ["True", "False"],
                        "correct_key": "T",
                        "explanation": "Đúng — câu cuối khẳng định việc chia sẻ việc nhà giúp Minh học kỹ năng sống và gắn kết gia đình.",
                        "source_ref": "10-U1 Reading",
                    },
                    {
                        "source_key": "10-U1-L8-Q11", "qtype": "matching", "skill": "vocab",
                        "prompt": "Match each verb with its household collocation (10-tu-vung.pdf Ex VI).",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {
                            "pairs": [
                                ["put out", "the rubbish"],
                                ["do", "the heavy lifting"],
                                ["take", "responsibility"],
                                ["prepare", "dinner for the family"],
                            ]
                        },
                        "explanation": "Bốn cụm từ cố định trọng tâm về việc nhà trong Unit 1 lớp 10.",
                        "source_ref": "10-tu-vung.pdf p.6 Ex VI",
                    },
                    {
                        "source_key": "10-U1-L8-Q12", "qtype": "matching", "skill": "vocab",
                        "prompt": "Match each Unit 1 term with its English definition (10-tu-vung.pdf Ex VIII).",
                        "options": [],
                        "correct_key": "",
                        "answer_payload": {
                            "pairs": [
                                ["homemaker", "a person who manages a home and looks after the family"],
                                ["benefit", "an advantage that something gives you"],
                                ["bond", "something that forms a close connection between people"],
                                ["chore", "a routine task that you do regularly at home"],
                            ]
                        },
                        "explanation": "Nối đúng 4 danh từ cốt lõi của Unit 1 với định nghĩa tiếng Anh.",
                        "source_ref": "10-tu-vung.pdf p.7 Ex VIII",
                    },
                ],
            },
        ]

    # 10-U2
    return [
        {
            "code": "10-U2-L7",
            "title": "Pronunciation & Phonetics — Clusters /kl/, /pl/, /gr/, /pr/ & Stress",
            "skill": "phonetics",
            "order_no": 7,
            "duration_min": 8,
            "review_status": "approved",
            "is_unit_test": False,
            "audio_url": "/static/audio/g10-u2-track12.mp3",
            "transcript": "/kl/: club, clean, class · /pl/: please, place, play · /gr/: green, group, ground · /pr/: practice, present, protect",
            "source_meta": {"source": "10-tu-vung.pdf Unit 2 Ex I-III (pages 12-13)", "version": "V4.0", "reviewer": "Nhóm biên soạn V4"},
            "content": {
                "objectives": [
                    "Nhận diện cụm phụ âm /kl/, /pl/, /gr/, /pr/, âm gạch chân và trọng âm từ chủ đề Humans and the Environment.",
                    "Tách biệt kết quả ngữ âm khỏi kỹ năng nói ghi âm.",
                ],
                "vocab": [
                    {"word": "cleaner /ˈkliːnə(r)/", "vi": "cụm /kl/"},
                    {"word": "plastic /ˈplæstɪk/", "vi": "cụm /pl/"},
                    {"word": "green /ɡriːn/", "vi": "cụm /gr/"},
                    {"word": "protect /prəˈtekt/", "vi": "cụm /pr/"},
                ],
                "grammar": "Phân biệt /kl/ (club, cloudy, classmate), /pl/ (place, player, please), /gr/ (green, group, growth), /pr/ (produce, prize, protect).",
                "minutes": 8,
                "writing_prompt": CURATED_PROMPTS["10-U2"]["writing"],
                "speaking_prompt": CURATED_PROMPTS["10-U2"]["speaking"],
            },
            "questions": [
                {
                    "source_key": "10-U2-L7-Q01", "qtype": "mcq", "skill": "phonetics",
                    "prompt": "Find the word whose underlined part is pronounced differently: you[th], toge[th]er, [th]under, [th]ousand.",
                    "options": ["you[th]", "toge[th]er", "[th]under", "[th]ousand"],
                    "correct_key": "B",
                    "explanation": "'together' có âm hữu thanh /ð/; 'youth', 'thunder', 'thousand' có âm vô thanh /θ/.",
                    "source_ref": "10-tu-vung.pdf p.12 Ex I.1",
                },
                {
                    "source_key": "10-U2-L7-Q02", "qtype": "mcq", "skill": "phonetics",
                    "prompt": "Find the word whose underlined part is pronounced differently: a[ch]ieve, [ch]emical, ar[ch]itect, [ch]aracter.",
                    "options": ["a[ch]ieve", "[ch]emical", "ar[ch]itect", "[ch]aracter"],
                    "correct_key": "A",
                    "explanation": "'achieve' có âm /tʃ/; 'chemical', 'architect', 'character' phát âm /k/.",
                    "source_ref": "10-tu-vung.pdf p.13 Ex I.6",
                },
                {
                    "source_key": "10-U2-L7-Q03", "qtype": "mcq", "skill": "phonetics",
                    "prompt": "Find the word whose underlined ending is pronounced differently: collect[ed], finish[ed], provid[ed], attract[ed].",
                    "options": ["collect[ed]", "finish[ed]", "provid[ed]", "attract[ed]"],
                    "correct_key": "B",
                    "explanation": "'finished' kết thúc bằng /ʃ/ nên -ed phát âm /t/; ba từ còn lại kết thúc bằng /t/ hoặc /d/ nên phát âm /ɪd/.",
                    "source_ref": "10-tu-vung.pdf p.13 Ex I.7",
                },
                {
                    "source_key": "10-U2-L7-Q04", "qtype": "mcq", "skill": "phonetics",
                    "prompt": "Choose the word that has a different stress pattern: improve, healthy, lifestyle, billion.",
                    "options": ["improve", "healthy", "lifestyle", "billion"],
                    "correct_key": "A",
                    "explanation": "'improve' (/ɪmˈpruːv/) nhấn âm tiết 2; 'healthy', 'lifestyle', 'billion' nhấn âm tiết 1.",
                    "source_ref": "10-tu-vung.pdf p.13 Ex II.2",
                },
                {
                    "source_key": "10-U2-L7-Q05", "qtype": "true_false", "skill": "phonetics",
                    "prompt": "True or False: 'club', 'cloudy' and 'classmate' all start with the consonant cluster /kl/.",
                    "options": ["True", "False"],
                    "correct_key": "T",
                    "explanation": "Đúng — cả ba từ đều mở đầu bằng cụm phụ âm /kl/.",
                    "source_ref": "10-tu-vung.pdf p.13 Ex III",
                },
                {
                    "source_key": "10-U2-L7-Q06", "qtype": "true_false", "skill": "phonetics",
                    "prompt": "True or False: 'protect' and 'provide' have their main stress on the first syllable.",
                    "options": ["True", "False"],
                    "correct_key": "F",
                    "explanation": "Sai — cả 'protect' (/prəˈtekt/) và 'provide' (/prəˈvaɪd/) đều nhấn âm tiết thứ hai.",
                    "source_ref": "10-tu-vung.pdf p.13 Ex II",
                },
                {
                    "source_key": "10-U2-L7-Q07", "qtype": "fill_blank", "skill": "phonetics",
                    "prompt": "Type the word from (prize / green / clip) that begins with the consonant cluster /gr/.",
                    "options": [],
                    "correct_key": "",
                    "answer_payload": {"accepted": ["green"]},
                    "explanation": "'green' bắt đầu bằng /gr/; 'prize' là /pr/ và 'clip' là /kl/.",
                    "source_ref": "10-tu-vung.pdf p.13 Ex III",
                },
                {
                    "source_key": "10-U2-L7-Q08", "qtype": "fill_blank", "skill": "phonetics",
                    "prompt": "Type the word from (place / group / predict) that begins with the consonant cluster /pl/.",
                    "options": [],
                    "correct_key": "",
                    "answer_payload": {"accepted": ["place"]},
                    "explanation": "'place' bắt đầu bằng /pl/; 'group' là /gr/ và 'predict' là /pr/.",
                    "source_ref": "10-tu-vung.pdf p.13 Ex III",
                },
            ],
        },
        {
            "code": "10-U2-L8",
            "title": "Unit 2 Test — Humans and the Environment Review",
            "skill": "mixed",
            "order_no": 8,
            "duration_min": 15,
            "review_status": "approved",
            "is_unit_test": True,
            "audio_url": None,
            "transcript": None,
            "source_meta": {"source": "10-tu-vung.pdf Unit 2 Ex IV-XII (pages 14-18, V4 curated)", "version": "V4.0", "reviewer": "Nhóm biên soạn V4"},
            "content": {
                "objectives": [
                    "Tổng hợp kiểm tra cuối Unit 2 lớp 10: từ vựng lối sống xanh, will / be going to / câu bị động, ngữ âm /kl/-/pl/-/gr/-/pr/ và đọc hiểu.",
                ],
                "vocab": [
                    {"word": "eco-friendly", "vi": "thân thiện với môi trường"},
                    {"word": "cut down on", "vi": "cắt giảm"},
                    {"word": "carbon footprint", "vi": "dấu chân carbon"},
                    {"word": "electrical appliances", "vi": "thiết bị điện"},
                ],
                "grammar": "Phân biệt 'will' (quyết định tức thời, dự đoán) với 'be going to' (kế hoạch đã định) và câu bị động (be + V3/ed).",
                "reading": (
                    "Class 10A1 is going to launch a Green Classroom week next Monday to reduce plastic waste and "
                    "save energy. Students have already placed separate recycling bins for paper and bottles at the "
                    "back of the room. Every afternoon, two monitors will check that all lights and fans are turned "
                    "off before the door is locked. The class hopes these small daily habits will lower their school's "
                    "carbon footprint."
                ),
                "minutes": 15,
                "writing_prompt": CURATED_PROMPTS["10-U2"]["writing"],
                "speaking_prompt": CURATED_PROMPTS["10-U2"]["speaking"],
            },
            "questions": [
                {
                    "source_key": "10-U2-L8-Q01", "qtype": "mcq", "skill": "vocab",
                    "prompt": "We are advised to cut ______ on electricity usage to reduce our carbon footprint.",
                    "options": ["up", "over", "down", "with"],
                    "correct_key": "C",
                    "explanation": "Cụm động từ: 'cut down on' = cắt giảm (10-tu-vung.pdf trang 17 Ex XI.5).",
                    "source_ref": "10-tu-vung.pdf p.17 Ex XI.5",
                },
                {
                    "source_key": "10-U2-L8-Q02", "qtype": "mcq", "skill": "grammar",
                    "prompt": "Used plastic bottles ______ and turned into eco-friendly bags at this factory.",
                    "options": ["recycle", "are recycled", "are recycling", "have recycled"],
                    "correct_key": "B",
                    "explanation": "Chủ ngữ vật 'Used plastic bottles' cần dạng bị động Hiện tại đơn: 'are recycled'.",
                    "source_ref": "10-U2 Grammar",
                },
                {
                    "source_key": "10-U2-L8-Q03", "qtype": "mcq", "skill": "phonetics",
                    "prompt": "Choose the word whose underlined part is pronounced differently: p[u]blic, r[u]bbish, [u]nion, prod[u]ct.",
                    "options": ["p[u]blic", "r[u]bbish", "[u]nion", "prod[u]ct"],
                    "correct_key": "C",
                    "explanation": "'union' (/ˈjuːniən/) có chữ 'u' phát âm /juː/; ba từ còn lại phát âm /ʌ/.",
                    "source_ref": "10-tu-vung.pdf p.13 Ex I.2",
                },
                {
                    "source_key": "10-U2-L8-Q04", "qtype": "mcq", "skill": "reading",
                    "prompt": "What will the two class monitors check every afternoon?",
                    "options": [
                        "That lights and fans are turned off before locking the door",
                        "That students buy new plastic bottles",
                        "That recycling bins are moved outside the school",
                        "That every student rides a motorbike",
                    ],
                    "correct_key": "A",
                    "explanation": "Bài đọc nêu: 'two monitors will check that all lights and fans are turned off before the door is locked.'",
                    "source_ref": "10-U2 Reading",
                },
                {
                    "source_key": "10-U2-L8-Q05", "qtype": "fill_blank", "skill": "vocab",
                    "prompt": "Fill in one word: Turning off electrical appliances when going out is an easy way to save ______.",
                    "options": [],
                    "correct_key": "",
                    "answer_payload": {"accepted": ["energy", "electricity"]},
                    "explanation": "'save energy' / 'save electricity' (tiết kiệm năng lượng/điện — 10-tu-vung.pdf trang 18 Ex XII.5).",
                    "source_ref": "10-tu-vung.pdf p.18 Ex XII.5",
                },
                {
                    "source_key": "10-U2-L8-Q06", "qtype": "fill_blank", "skill": "vocab",
                    "prompt": "Fill in one word: We shouldn't throw away used bottles; instead, we should sort and ______ them.",
                    "options": [],
                    "correct_key": "",
                    "answer_payload": {"accepted": ["recycle", "reuse"]},
                    "explanation": "'sort and recycle' (phân loại và tái chế — 10-tu-vung.pdf trang 18 Ex XII.4).",
                    "source_ref": "10-tu-vung.pdf p.18 Ex XII.4",
                },
                {
                    "source_key": "10-U2-L8-Q07", "qtype": "fill_blank", "skill": "grammar",
                    "prompt": "Complete the passive verb: More trees will be ______ (plant) in the school yard next Sunday.",
                    "options": [],
                    "correct_key": "",
                    "answer_payload": {"accepted": ["planted"]},
                    "explanation": "Cấu trúc bị động tương lai: 'will be + V3/ed' → 'planted'.",
                    "source_ref": "10-U2 Grammar",
                },
                {
                    "source_key": "10-U2-L8-Q08", "qtype": "true_false", "skill": "reading",
                    "prompt": "True or False: Class 10A1 plans to start its Green Classroom week next Monday.",
                    "options": ["True", "False"],
                    "correct_key": "T",
                    "explanation": "Đúng — câu đầu nêu 'Class 10A1 is going to launch a Green Classroom week next Monday.'",
                    "source_ref": "10-U2 Reading",
                },
                {
                    "source_key": "10-U2-L8-Q09", "qtype": "true_false", "skill": "reading",
                    "prompt": "True or False: The class has not prepared any recycling bins yet.",
                    "options": ["True", "False"],
                    "correct_key": "F",
                    "explanation": "Sai — bài đọc nói học sinh đã đặt thùng tái chế riêng cho giấy và chai ở cuối lớp.",
                    "source_ref": "10-U2 Reading",
                },
                {
                    "source_key": "10-U2-L8-Q10", "qtype": "true_false", "skill": "reading",
                    "prompt": "True or False: The class aims to lower the school's carbon footprint through daily habits.",
                    "options": ["True", "False"],
                    "correct_key": "T",
                    "explanation": "Đúng — câu cuối nêu lớp hy vọng những thói quen nhỏ hằng ngày giúp giảm dấu chân carbon của trường.",
                    "source_ref": "10-U2 Reading",
                },
                {
                    "source_key": "10-U2-L8-Q11", "qtype": "matching", "skill": "vocab",
                    "prompt": "Match each green verb with its suitable object (10-tu-vung.pdf Ex V).",
                    "options": [],
                    "correct_key": "",
                    "answer_payload": {
                        "pairs": [
                            ["adopt", "a greener lifestyle"],
                            ["raise", "people's awareness"],
                            ["turn off", "electrical appliances"],
                            ["pick up", "litter in the school yard"],
                        ]
                    },
                    "explanation": "Bốn cụm hành động xanh tiêu biểu trong Unit 2 lớp 10.",
                    "source_ref": "10-tu-vung.pdf p.14-15 Ex V",
                },
                {
                    "source_key": "10-U2-L8-Q12", "qtype": "matching", "skill": "vocab",
                    "prompt": "Match each environmental term with its English meaning (10-tu-vung.pdf Ex IX).",
                    "options": [],
                    "correct_key": "",
                    "answer_payload": {
                        "pairs": [
                            ["environment", "the natural world where people, animals and plants live"],
                            ["harmful", "causing damage or injury to somebody or something"],
                            ["recycle", "treat used items so they can be used again"],
                            ["lifestyle", "the way in which a person lives and works"],
                        ]
                    },
                    "explanation": "Nối đúng 4 thuật ngữ môi trường với định nghĩa tiếng Anh trong 10-tu-vung.pdf trang 16–17.",
                    "source_ref": "10-tu-vung.pdf p.16-17 Ex IX",
                },
            ],
        },
    ]


def upgrade() -> dict:
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    # 1. Rebalance placement listening MCQs so they don't repeat CDABCDA
    pl_qs = data["placement"]["listening_questions"]
    for idx, q in enumerate(pl_qs, start=19):
        q.setdefault("qtype", "mcq")
        q["source_key"] = f"PL-25-Q{idx:02d}"
    _rebalance_mcq_list(pl_qs, "PL-25")

    total_lessons = 0
    total_questions = 0
    key_counts: Counter[str] = Counter()

    for unit in data["units"]:
        ucode = unit["code"]
        prompts = CURATED_PROMPTS[ucode]
        # Remove any existing L7/L8 if re-running idempotently
        base_lessons = [l for l in unit["lessons"] if not l["code"].endswith(("-L7", "-L8"))]

        for lesson in base_lessons:
            lcode = lesson["code"]
            lesson["duration_min"] = int(lesson.get("content", {}).get("minutes") or 10)
            lesson["review_status"] = "approved"
            lesson["is_unit_test"] = False
            lesson["source_meta"] = {
                "source": f"Global Success {unit['grade']} {ucode} ({lcode})",
                "version": "V4.0",
                "reviewer": "Nhóm biên soạn V4",
                "teacher_note": prompts["teacher_note"],
            }
            content = lesson.setdefault("content", {})
            content["writing_prompt"] = prompts["writing"]
            content["speaking_prompt"] = prompts["speaking"]

            ph_set = L2_PHONETICS_INDICES.get(lcode, set())
            for q_idx, q in enumerate(lesson["questions"], start=1):
                q["qtype"] = q.get("qtype", "mcq")
                q["source_key"] = f"{lcode}-Q{q_idx:02d}"
                q["review_status"] = "approved"
                q.setdefault("source_ref", f"{lcode}#{q_idx}")
                if q_idx in ph_set:
                    q["skill"] = "phonetics"
            _rebalance_mcq_list(lesson["questions"], lcode)

        # Append L7 & L8
        new_lessons = _new_components_for_unit(ucode)
        for nl in new_lessons:
            _rebalance_mcq_list(nl["questions"], nl["code"])
        unit["lessons"] = base_lessons + new_lessons

        for lesson in unit["lessons"]:
            total_lessons += 1
            for q in lesson["questions"]:
                total_questions += 1
                if q.get("qtype", "mcq") == "mcq":
                    key_counts[q["correct_key"]] += 1

    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"lessons": total_lessons, "questions": total_questions, "mcq_keys": dict(sorted(key_counts.items()))}


if __name__ == "__main__":
    print(upgrade())
