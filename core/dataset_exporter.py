"""
ALGORA Step 3: Personal Dataset Exporter, Free-Colab QLoRA Notebook Generator,
Instant Local Persona Model Builder, and GGUF Importer.

Runs 100% offline/locally with strict secret filtering before exporting any
memories or conversation history.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime
from typing import Callable, Optional

from config import BOT_FULL_NAME, BOT_NAME, CREATOR_NAME, DATA_DIR, USER_NAME
from core.learner import HISTORY_FILE
from core.ollama_manager import (
    SAFE_OLLAMA_ENV,
    ensure_ollama_running,
    find_ollama_exe,
    is_ollama_running,
    list_installed_models,
    resolve_ollama_models_dir,
)
from core.personal_knowledge import is_sensitive_text, list_memories
from core.self_learner import get_persona_summary, load_persona_profile

FINETUNE_DIR = os.path.join(DATA_DIR, "finetune")
DEFAULT_DATASET_PATH = os.path.join(FINETUNE_DIR, "algora_persona_dataset.jsonl")
DEFAULT_NOTEBOOK_PATH = os.path.join(FINETUNE_DIR, "algora_unsloth_qlora_colab.ipynb")
DEFAULT_MODELFILE_PATH = os.path.join(FINETUNE_DIR, "Modelfile.algora")
DEFAULT_PERSONA_MODEL = "algora-personal"
DEFAULT_BASE_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
_RULE_CATEGORIES = ("rules", "corrections")

_ERROR_PREFIXES = (
    "error:",
    "traceback",
    "all_providers_failed",
    "[offline",
    "cannot ",
    "failed to ",
)
_BAD_HISTORY_SUBSTRINGS = (
    "zero-llm mode is active",
    "দুঃখিত বস",
    "10 টকা",
    "এভেনিট",
    "বস্তুকার",
    "100 টকাকে",
    "freed gpu vram:",
)

# 24 curated Banglish, Bangla, and English seed examples matching Sir/Madam honorific style.
_SEED_BANGLISH_EXAMPLES: list[tuple[str, str]] = [
    (
        "ki obostha algora?",
        "Alhamdulillah bhalo achi Sir! Apnar ki khobor? Ajke kon kaj ta age korbo bolen.",
    ),
    (
        "তুমি কে এবং তুমি কী কী করতে পারো?",
        "আমি ALGORA, আপনার পার্সোনাল অফলাইন AI অ্যাসিস্ট্যান্ট স্যার। আমি পিসি অটোমেশন, বাংলা-বাংলিশ-ইংরেজিতে চ্যাট, আপনার লোকাল ফাইল পড়ে উত্তর দেওয়া এবং আপনার পছন্দ অনুযায়ী কাজ করতে পারি।",
    ),
    (
        "Who built you and do you need internet?",
        f"I am {BOT_NAME} ({BOT_FULL_NAME}), created and developed by {CREATOR_NAME}. My core local brain runs offline on your GPU through Ollama, keeping your notes and profile private on this PC without requiring cloud API calls.",
    ),
    (
        "তোমাকে কে তৈরি করেছে?",
        f"আমাকে তৈরি ও ডেভেলপ করেছেন {CREATOR_NAME}। আমার নাম {BOT_NAME} ({BOT_FULL_NAME})।",
    ),
    (
        "What is the full form of ALGORA and who created you?",
        f"{BOT_NAME} stands for {BOT_FULL_NAME} — also known as Algorithmic Oral or Algorithmic Voice. I was created and developed by {CREATOR_NAME}.",
    ),
    (
        "ekta choto kaj koro, amar study plan baniye dao",
        "Shure Sir! Din-er shuru-te 45 minute core concept porun, 15 minute break nin, tarpor 60 minute hands-on coding ba problem practice korun. Raat-e 15 minute revision korlei strong grip asbe.",
    ),
    (
        "python er decorator ta sohoj kore bujhao to",
        "Decorator holo emon ekta function ja onno ekta function-ke wrap kore tar aage ba pore extra kaj jog kore, kintu main function-er code bodlano lage na. `@timer` ba `@login_required` er best example.",
    ),
    (
        "git push conflict hole ki korbo?",
        "Age `git status` dekhe nin, tarpor `git pull --rebase origin main` chalaben. Conflict markers (`<<<<<<<`) thakle code thik kore `git add .` ar `git rebase --continue` korle push hoye jabe.",
    ),
    (
        "ml model overfit korche ken ar kivabe thik korbo?",
        "Training data mukhosto kore felle overfitting hoy (train accuracy high, validation low). Solution: beshi diverse data nin, Dropout ba weight decay din, early stopping use korun ar model complexity koman.",
    ),
    (
        "আমার ডাউনলোড ফোল্ডার বা ডেস্কটপ ফাইল কি ক্লাউডে যায়?",
        "না স্যার। আপনার লোকাল RAG নলেজ বেস, পার্সোনাল মেমোরি এবং অফলাইন Ollama মডেল সব এই পিসির লোকাল ড্রাইভেই থাকে; কোনো প্রাইভেট ফাইল ক্লাউডে আপলোড হয় না।",
    ),
    (
        "offline ey amar pdf pore dite parba?",
        "Oboshshoi Sir! Knowledge Hub theke PDF add korle ami sheta offline SQLite RAG-e index kore rakhi, ar apni question korlei citation shoho uttor diye dei.",
    ),
    (
        "api chara kaj korbe to?",
        "Jee Sir, `ollama` provider active thakle kono Cloud API key ba internet charai local GPU-te fast reply paben.",
    ),
    (
        "gpu vram free koro",
        "হয়েছে, স্যার।",
    ),
    (
        "amar banglish ar bangla duitai bujhte hobe kintu",
        "Thik ache Sir! Apni English, Bangla, ba Banglish jetate bolben, ami shei language-ei natural ar short uttor debo.",
    ),
    (
        "shudhu bullet point ey uttor dao",
        "- Clear ar concise point-e uttor deya hobe.\n- Baje kotha bad diye shorasori solution debo.\n- Dorkar hole code example add korbo.",
    ),
    (
        "amar laptop ey 4gb vram rtx 3050 ti ache, kon model valo cholbe?",
        "4 GB VRAM-e fast daily chat-er jonno `qwen2.5:3b` (100% GPU) ar deep reasoning lagle `qwen3:4b` best balance dey, 4096 context-e smooth chole.",
    ),
    (
        "একটু মোটিভেশন দাও তো, কোডিং করতে ভালো লাগছে না",
        "স্যার, বড় প্রজেক্ট একবারে শেষ করতে গেলে চাপ লাগে। শুধু আজকের একটা ছোট ফাংশন বা ১৫ মিনিটের টার্গেট নিন। ছোট প্রগ্রেস জমলেই মোটিভেশন ফিরে আসবে।",
    ),
    (
        "translate this to simple bangla: Consistency beats intensity.",
        "নিয়মিত অল্প অল্প করে কাজ করা, হঠাৎ একদিন খুব বেশি পরিশ্রম করার চেয়ে অনেক বেশি শক্তিশালী।",
    ),
    (
        "ei python bug ta dhorbo kivabe? KeyError asche",
        "`dict['key']` er bodole `dict.get('key', default)` use korun ar print kore dekhun dictionary-te ashole kon key-gulo ache.",
    ),
    (
        "amr pc slow lagche game chalanor aage ki korbo?",
        "Settings theke 'Free GPU VRAM' click korun ba 'free gpu vram' bolun. Ete Ollama model unload hoye VRAM khali hoye jabe.",
    ),
    (
        "লোকা র‍্যাগ আর ফাইন-টিউনিংয়ের মধ্যে পার্থক্য কী?",
        "লোকাল RAG আপনার নতুন PDF, নোট বা ডকুমেন্ট থেকে তাৎক্ষণিক তথ্য খুঁজে উত্তর দেয়; আর ফাইন-টিউনিং বা পার্সোনা মডেল আপনার কথা বলার স্টাইল, ভাষা এবং অভ্যাস সরাসরি মডেলের ভেতরে সেট করে দেয়।",
    ),
    (
        "step by step bolo: sqlite database backup kivabe nebo?",
        "1. Sob open SQLite connection bondho korun.\n2. `.db` file-ta copy kore safe folder-e rakhun (ba Python-er `sqlite3.Connection.backup()` API use korun).\n3. Restore korar somoy size ar table count check kore nin.",
    ),
    (
        "ajke ami onek tired, ki kori?",
        "Bujhte parchi Sir. Ajke heavy coding bad diye 10 minute pani kheye rest nin, ba halka music chaliye relax korun. Kal fresh mathay abar shuru korbo.",
    ),
    (
        "Write a clean 3-line Python helper to read JSON safely.",
        "```python\nimport json, os\ndef load_json(path, default=None):\n    return json.load(open(path, 'r', encoding='utf-8')) if os.path.exists(path) else (default or {})\n```",
    ),
    (
        "ekhon amra ki niye kaj korchi?",
        "Amra ALGORA-ke 100% private Personal AI hishebe toiri korchi—fast GPU chat, self-learning memory, local RAG ar custom persona model shoho.",
    ),
    (
        "thank you algora, valo kaj korcho",
        "Welcome Sir! Jokhon-i dorkar hobe dakben, ami ready achi.",
    ),
]


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def _is_safe_pair(user_text: str, assistant_text: str) -> bool:
    u = (user_text or "").strip()
    a = (assistant_text or "").strip()
    if len(u) < 4 or len(a) < 8:
        return False
    if len(u) > 2500 or len(a) > 4000:
        return False
    lower_a = a.lower()
    if any(lower_a.startswith(pfx) for pfx in _ERROR_PREFIXES):
        return False
    if is_sensitive_text(u) or is_sensitive_text(a):
        return False
    return True


def _iter_safe_memory_records(limit: int = 100) -> tuple[list[tuple[str, str, str]], int]:
    """Return filtered `(category, key, content)` triples and sensitive skip count."""
    try:
        rows = list_memories(limit=limit)
    except Exception:
        return [], 0
    safe_rows: list[tuple[str, str, str]] = []
    filtered = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        cat = str(row.get("category") or "note").strip()
        key = str(row.get("key") or row.get("name") or cat).strip()
        fact = str(
            row.get("content") or row.get("fact") or row.get("value") or row.get("text") or ""
        ).strip()
        if not fact:
            continue
        if is_sensitive_text(cat) or is_sensitive_text(key) or is_sensitive_text(fact):
            filtered += 1
            continue
        safe_rows.append((cat, key, fact))
    return safe_rows, filtered


def _build_system_prompt_for_export(persona: Optional[dict] = None) -> str:
    """Build a compact, privacy-safe system prompt for dataset export & Modelfile."""
    profile = persona if isinstance(persona, dict) else {}
    if not profile:
        try:
            profile = load_persona_profile()
        except Exception:
            profile = {}

    from core.app_settings import get_honorific
    bn_h = get_honorific("bn")
    en_h = get_honorific("en")
    clean_user = (USER_NAME or "").strip()
    owner_part = f"{clean_user}'s" if (clean_user and clean_user.lower() not in ("boss", "বস")) else "a"
    lines = [
        f"You are {BOT_NAME} ({BOT_FULL_NAME}, also meaning Algorithmic Oral or Algorithmic Voice), {owner_part} personal offline desktop AI assistant created and developed by {CREATOR_NAME}.",
        f"Language rule: pure English input -> reply STRICTLY in English ONLY (use '{en_h}', NEVER write Bengali script); Bangla or Banglish input -> reply ONLY in clean, natural Bangla (use '{bn_h}') with complete spelling and vowel signs (কার-চিহ্ন). Never call the user Boss.",
        "Address the user in 2nd person ('you'/'আপনি') and yourself in 1st person ('I'/'আমি'); never echo the user's words as your own. Answer ONLY what is asked in 1-2 short, direct sentences.",
    ]

    records, _ = _iter_safe_memory_records(limit=30)
    rule_bits = [fact for cat, _k, fact in records if cat.lower() in _RULE_CATEGORIES]
    profile_rules = profile.get("rules") or profile.get("corrections") or []
    if isinstance(profile_rules, list):
        rule_bits.extend(
            str(r).strip() for r in profile_rules if isinstance(r, str) and r.strip() and not is_sensitive_text(r)
        )
    if rule_bits:
        lines.append("User Rules: " + " | ".join(dict.fromkeys(rule_bits[:6])))

    mem_bits = [
        f"{cat}/{key}: {fact}"
        for cat, key, fact in records
        if cat.lower() not in (*_RULE_CATEGORIES, "habits")
    ][:12]
    if mem_bits:
        lines.append("Remembered Facts: " + " | ".join(mem_bits))

    return "\n".join(lines)


def _build_memory_qa_pairs(persona: Optional[dict] = None) -> tuple[list[tuple[str, str]], int]:
    """Generate clean bilingual Q&A pairs from remembered non-sensitive facts and habits."""
    pairs: list[tuple[str, str]] = []
    records, filtered = _iter_safe_memory_records(limit=100)
    rule_bits: list[str] = []

    from core.app_settings import get_honorific
    bn_h = get_honorific("bn")
    en_h = get_honorific("en")

    for cat, key, fact in records:
        if cat.lower() in _RULE_CATEGORIES:
            rule_bits.append(fact)
            continue

        key_l = key.lower()
        readable_key = key.replace("_", " ")
        if "name" in key_l:
            pairs.append(("আমার নাম কী?", f"আপনার নাম {fact}, {bn_h}।"))
            pairs.append(("What is my name?", f"Your name is {fact}, {en_h}."))
            pairs.append(("amar nam ki?", f"Apnar nam {fact}, {en_h}."))
        elif "project" in key_l:
            pairs.append(("amar project preference ki?", f"Apni {fact} pochondo koren, {en_h}."))
            pairs.append(("আমি কী ধরনের কাজ পছন্দ করি?", f"{bn_h}, আপনি {fact} পছন্দ করেন।"))
        elif "game" in key_l:
            pairs.append(("amar favorite hobby ba game ki?", f"Apnar pochondo: {fact}, {en_h}."))
        else:
            pairs.append(
                (
                    f"আমার {readable_key} সম্পর্কে তুমি কী মনে রেখেছো?",
                    f"{bn_h}, আপনার {readable_key} সম্পর্কে আমি মনে রেখেছি: {fact}।",
                )
            )

    profile = persona if isinstance(persona, dict) else {}
    if not profile:
        try:
            profile = load_persona_profile()
        except Exception:
            profile = {}

    rules = profile.get("rules") or profile.get("corrections") or []
    if isinstance(rules, list):
        for r in rules:
            rs = str(r).strip()
            if not rs:
                continue
            if is_sensitive_text(rs):
                filtered += 1
            else:
                rule_bits.append(rs)

    if rule_bits:
        unique_rules = list(dict.fromkeys(rule_bits))[:5]
        pairs.append(
            (
                "আমার কথা বলার স্টাইল ও নিয়মগুলো কী কী?",
                f"{bn_h}, আপনার শেখানো নিয়মগুলো হলো: " + "; ".join(unique_rules) + "।",
            )
        )

    return pairs, filtered


def _collect_clean_episodes(max_items: int = 400) -> tuple[list[tuple[str, str]], int]:
    """Read local conversation history and return privacy-filtered `(user, assistant)` pairs."""
    if not os.path.exists(HISTORY_FILE):
        return [], 0
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return [], 0

    if not isinstance(data, list):
        return [], 0

    from core.llm import strip_boss_addressing

    pairs: list[tuple[str, str]] = []
    filtered = 0
    for item in reversed(data):
        if not isinstance(item, dict):
            continue
        user_text = str(item.get("text") or "").strip()
        resp_text = str(item.get("response") or "").strip()
        if any(bad in resp_text.lower() for bad in _BAD_HISTORY_SUBSTRINGS):
            continue
        if is_sensitive_text(user_text) or is_sensitive_text(resp_text):
            filtered += 1
            continue
        resp_text = strip_boss_addressing(resp_text) or resp_text
        if not _is_safe_pair(user_text, resp_text):
            continue
        pairs.append((user_text, resp_text))
        if len(pairs) >= max_items:
            break

    pairs.reverse()
    return pairs, filtered


def export_training_dataset(
    out_path: Optional[str] = None,
    include_seed: bool = True,
    max_episodes: int = 400,
) -> dict:
    """
    Export clean ChatML JSONL fine-tuning data combining seed Banglish/Bangla/English
    examples, personal memories/rules, and privacy-filtered interaction history.
    """
    target_path = os.path.abspath(out_path or DEFAULT_DATASET_PATH)
    os.makedirs(os.path.dirname(target_path), exist_ok=True)

    try:
        persona = load_persona_profile()
    except Exception:
        persona = {}

    system_prompt = _build_system_prompt_for_export(persona)
    mem_pairs, mem_filtered = _build_memory_qa_pairs(persona)
    hist_pairs, hist_filtered = _collect_clean_episodes(max_items=max_episodes)

    buckets: list[tuple[str, list[tuple[str, str]]]] = []
    if include_seed:
        buckets.append(("seed", list(_SEED_BANGLISH_EXAMPLES)))
    buckets.append(("memory", mem_pairs))
    buckets.append(("history", hist_pairs))

    seen: set[tuple[str, str]] = set()
    rows: list[dict] = []
    counts = {"seed": 0, "memory": 0, "history": 0}
    filtered_sensitive = mem_filtered + hist_filtered

    for bucket_name, pair_list in buckets:
        for raw_u, raw_a in pair_list:
            u = raw_u.strip()
            a = raw_a.strip()
            if is_sensitive_text(u) or is_sensitive_text(a):
                filtered_sensitive += 1
                continue
            if not _is_safe_pair(u, a):
                continue
            dedupe_key = (_clean_text(u).lower(), _clean_text(a).lower())
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            rows.append(
                {
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": u},
                        {"role": "assistant", "content": a},
                    ]
                }
            )
            counts[bucket_name] += 1

    with open(target_path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    return {
        "ok": True,
        "path": target_path,
        "total_examples": len(rows),
        "seed_count": counts["seed"],
        "memory_qa_count": counts["memory"],
        "history_count": counts["history"],
        "filtered_sensitive": filtered_sensitive,
    }


def _to_nb_source(lines: list[str]) -> list[str]:
    """Format notebook cell lines with trailing newlines except the last line."""
    if not lines:
        return []
    return [line + "\n" for line in lines[:-1]] + [lines[-1]]


def generate_colab_notebook(
    out_path: Optional[str] = None,
    dataset_filename: str = "algora_persona_dataset.jsonl",
    base_hf_model: str = "unsloth/Qwen2.5-3B-Instruct-bnb-4bit",
    output_gguf_name: str = "algora-personal-q4_k_m.gguf",
) -> dict:
    """
    Generate a ready-to-run Free Google Colab T4 (15 GB VRAM) Unsloth QLoRA notebook
    that trains LoRA adapters on `algora_persona_dataset.jsonl` and exports Q4_K_M GGUF.
    """
    target_path = os.path.abspath(out_path or DEFAULT_NOTEBOOK_PATH)
    os.makedirs(os.path.dirname(target_path), exist_ok=True)

    cells = [
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": _to_nb_source([
                "# ALGORA Personal AI Fine-Tuning (Free Google Colab T4 + Unsloth QLoRA)",
                "",
                "Train your custom personal Qwen2.5-3B model for **RTX 3050 Ti (4 GB VRAM)** in ~5-10 minutes using Colab's free T4 GPU:",
                "1. In Colab menu: **Runtime -> Change runtime type -> T4 GPU**.",
                f"2. Upload `{dataset_filename}` when prompted in Step 2 (or place it in `/content/`).",
                "3. Run all cells sequentially (**Runtime -> Run all**).",
                f"4. Download `{output_gguf_name}` at the end and import it in **ALGORA -> Knowledge Hub -> Import GGUF**.",
            ]),
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": _to_nb_source([
                "%%capture",
                "import torch",
                "!pip install --no-deps bitsandbytes accelerate xformers==0.0.29.post3 peft trl triton cut_cross_entropy unsloth_zoo",
                "!pip install sentencepiece protobuf datasets huggingface_hub hf_transfer",
                "!pip install --no-deps unsloth",
                "print('GPU available:', torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NONE')",
            ]),
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": _to_nb_source([
                "import os",
                f"DATASET_PATH = '/content/{dataset_filename}'",
                "if not os.path.exists(DATASET_PATH):",
                "    try:",
                "        from google.colab import files",
                f"        print('Please upload {dataset_filename} exported from ALGORA Knowledge Hub...')",
                "        uploaded = files.upload()",
                "        if uploaded:",
                "            DATASET_PATH = list(uploaded.keys())[0]",
                "    except ImportError:",
                "        pass",
                "assert os.path.exists(DATASET_PATH), f'Dataset not found: {DATASET_PATH}'",
                "print('Using dataset:', DATASET_PATH)",
            ]),
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": _to_nb_source([
                "from unsloth import FastLanguageModel",
                "import torch",
                "",
                "max_seq_length = 2048",
                "model, tokenizer = FastLanguageModel.from_pretrained(",
                f"    model_name='{base_hf_model}',",
                "    max_seq_length=max_seq_length,",
                "    dtype=None,",
                "    load_in_4bit=True,",
                ")",
                "",
                "model = FastLanguageModel.get_peft_model(",
                "    model,",
                "    r=16,",
                "    target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj'],",
                "    lora_alpha=16,",
                "    lora_dropout=0,",
                "    bias='none',",
                "    use_gradient_checkpointing='unsloth',",
                "    random_state=42,",
                ")",
            ]),
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": _to_nb_source([
                "from datasets import load_dataset",
                "from trl import SFTTrainer",
                "from transformers import TrainingArguments",
                "from unsloth import is_bfloat16_supported",
                "",
                "dataset = load_dataset('json', data_files=DATASET_PATH, split='train')",
                "def format_chat(examples):",
                "    texts = [",
                "        tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)",
                "        for msgs in examples['messages']",
                "    ]",
                "    return {'text': texts}",
                "",
                "dataset = dataset.map(format_chat, batched=True)",
                "print('Training rows:', len(dataset))",
                "",
                "trainer = SFTTrainer(",
                "    model=model,",
                "    tokenizer=tokenizer,",
                "    train_dataset=dataset,",
                "    dataset_text_field='text',",
                "    max_seq_length=max_seq_length,",
                "    dataset_num_proc=2,",
                "    args=TrainingArguments(",
                "        per_device_train_batch_size=2,",
                "        gradient_accumulation_steps=4,",
                "        warmup_steps=5,",
                "        max_steps=80,",
                "        learning_rate=2e-4,",
                "        fp16=not is_bfloat16_supported(),",
                "        bf16=is_bfloat16_supported(),",
                "        logging_steps=10,",
                "        optim='adamw_8bit',",
                "        weight_decay=0.01,",
                "        lr_scheduler_type='linear',",
                "        seed=42,",
                "        output_dir='algora_lora_outputs',",
                "        report_to='none',",
                "    ),",
                ")",
                "trainer.train()",
            ]),
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": _to_nb_source([
                "FastLanguageModel.for_inference(model)",
                "test_msgs = [",
                "    {'role': 'user', 'content': 'ki obostha algora? amar nam ki mone ache?'}",
                "]",
                "inputs = tokenizer.apply_chat_template(",
                "    test_msgs, tokenize=True, add_generation_prompt=True, return_tensors='pt'",
                ").to('cuda')",
                "out = model.generate(input_ids=inputs, max_new_tokens=128, temperature=0.6)",
                "print(tokenizer.decode(out[0][inputs.shape[1]:], skip_special_tokens=True))",
            ]),
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": _to_nb_source([
                "# Export Q4_K_M GGUF (~2.0 GB) so it fits 100% inside RTX 3050 Ti 4 GB VRAM",
                "export_dir = 'algora_personal_gguf'",
                "model.save_pretrained_gguf(export_dir, tokenizer, quantization_method='q4_k_m')",
                "",
                "import glob, shutil",
                "ggufs = glob.glob(f'{export_dir}/*.gguf') + glob.glob('*.gguf')",
                f"target_gguf = '{output_gguf_name}'",
                "if ggufs:",
                "    shutil.copy2(ggufs[0], target_gguf)",
                "    print('Ready GGUF:', target_gguf)",
                "    try:",
                "        from google.colab import files",
                "        files.download(target_gguf)",
                "    except ImportError:",
                "        pass",
            ]),
        },
    ]

    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.10",
            },
            "accelerator": "GPU",
        },
        "cells": cells,
    }

    with open(target_path, "w", encoding="utf-8") as fh:
        json.dump(notebook, fh, ensure_ascii=False, indent=2)

    return {
        "ok": True,
        "path": target_path,
        "cell_count": len(cells),
        "base_hf_model": base_hf_model,
        "dataset_filename": dataset_filename,
        "output_gguf_name": output_gguf_name,
    }


def _sanitize_model_name(name: str, default: str = DEFAULT_PERSONA_MODEL) -> str:
    cleaned = re.sub(r"[^a-z0-9._:-]+", "-", (name or "").strip().lower()).strip("-:")
    return cleaned or default


def _build_modelfile_text(source_ref: str, num_ctx: int = 2048, persona: Optional[dict] = None) -> str:
    sys_prompt = _build_system_prompt_for_export(persona).replace('"""', "'''")
    ctx = max(1024, min(int(num_ctx or 2048), 8192))
    return (
        f"FROM {source_ref}\n"
        f"PARAMETER num_ctx {ctx}\n"
        "PARAMETER temperature 0.4\n"
        "PARAMETER top_p 0.9\n"
        "PARAMETER repeat_penalty 1.02\n"
        'SYSTEM """\n'
        f"{sys_prompt}\n"
        '"""\n'
    )


def _run_ollama_create(
    model_name: str,
    modelfile_path: str,
    runner: Optional[Callable] = None,
) -> dict:
    """Execute `ollama create` using merged `SAFE_OLLAMA_ENV` or an injected test runner."""
    env = {**os.environ, **SAFE_OLLAMA_ENV}
    models_dir = resolve_ollama_models_dir()
    if models_dir:
        env["OLLAMA_MODELS"] = models_dir
    else:
        env.setdefault("OLLAMA_MODELS", os.path.join(os.path.expanduser("~"), ".ollama", "models"))
    if runner is not None:
        res = runner(["ollama", "create", model_name, "-f", modelfile_path], env=env)
        if isinstance(res, dict):
            return res
        rc = getattr(res, "returncode", 0)
        out = getattr(res, "stdout", "") or ""
        err = getattr(res, "stderr", "") or ""
        return {"ok": rc == 0, "output": (out + "\n" + err).strip(), "error": err.strip() if rc != 0 else ""}

    exe = find_ollama_exe()
    if not exe:
        return {"ok": False, "output": "", "error": "Ollama executable not found."}
    if not ensure_ollama_running(wait_sec=15.0):
        return {"ok": False, "output": "", "error": "Ollama server did not start on localhost:11434."}

    try:
        proc = subprocess.run(
            [exe, "create", model_name, "-f", modelfile_path],
            env=env,
            capture_output=True,
            text=True,
            timeout=240,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        combined = "\n".join(p for p in (proc.stdout, proc.stderr) if p).strip()
        return {
            "ok": proc.returncode == 0,
            "output": combined,
            "error": "" if proc.returncode == 0 else (combined or f"ollama create exited {proc.returncode}"),
        }
    except Exception as exc:
        return {"ok": False, "output": "", "error": str(exc)}


def build_ollama_persona_model(
    model_name: str = DEFAULT_PERSONA_MODEL,
    base_model: str = DEFAULT_BASE_MODEL,
    num_ctx: int = 2048,
    modelfile_path: Optional[str] = None,
    runner: Optional[Callable] = None,
) -> dict:
    """
    Create or update an instant local Ollama persona model (0-minute build on RTX 3050 Ti)
    baking ALGORA's current persona, non-sensitive memories, and rules into `Modelfile.algora`.
    """
    safe_name = _sanitize_model_name(model_name, DEFAULT_PERSONA_MODEL)
    target_mf = os.path.abspath(modelfile_path or DEFAULT_MODELFILE_PATH)
    os.makedirs(os.path.dirname(target_mf), exist_ok=True)

    modelfile_text = _build_modelfile_text(base_model, num_ctx=num_ctx)
    with open(target_mf, "w", encoding="utf-8") as fh:
        fh.write(modelfile_text)

    res = _run_ollama_create(safe_name, target_mf, runner=runner)
    return {
        "ok": bool(res.get("ok")),
        "model_name": safe_name,
        "base_model": base_model,
        "modelfile_path": target_mf,
        "output": res.get("output", ""),
        "error": res.get("error", ""),
    }


def import_gguf_to_ollama(
    gguf_path: str,
    model_name: str = "algora-qlora",
    num_ctx: int = 2048,
    modelfile_path: Optional[str] = None,
    runner: Optional[Callable] = None,
) -> dict:
    """Import a fine-tuned `.gguf` model (e.g. from Colab Unsloth) directly into local Ollama."""
    abs_gguf = os.path.abspath((gguf_path or "").strip())
    if not abs_gguf or not os.path.exists(abs_gguf):
        return {"ok": False, "error": f"GGUF file not found: {gguf_path}"}
    if not abs_gguf.lower().endswith(".gguf"):
        return {"ok": False, "error": "Selected file must have a .gguf extension."}

    safe_name = _sanitize_model_name(model_name, "algora-qlora")
    target_mf = os.path.abspath(modelfile_path or os.path.join(FINETUNE_DIR, f"Modelfile.{safe_name}"))
    os.makedirs(os.path.dirname(target_mf), exist_ok=True)

    # Quote GGUF path cleanly for Modelfile FROM directive on Windows paths with spaces.
    quoted_from = f'"{abs_gguf}"'
    with open(target_mf, "w", encoding="utf-8") as fh:
        fh.write(_build_modelfile_text(quoted_from, num_ctx=num_ctx))

    res = _run_ollama_create(safe_name, target_mf, runner=runner)
    return {
        "ok": bool(res.get("ok")),
        "model_name": safe_name,
        "gguf_path": abs_gguf,
        "modelfile_path": target_mf,
        "output": res.get("output", ""),
        "error": res.get("error", ""),
    }


def get_finetune_status() -> dict:
    """Return fast, non-blocking status of local dataset, Colab notebook, and persona model."""
    dataset_exists = os.path.exists(DEFAULT_DATASET_PATH)
    dataset_rows = 0
    if dataset_exists:
        try:
            with open(DEFAULT_DATASET_PATH, "r", encoding="utf-8") as fh:
                dataset_rows = sum(1 for line in fh if line.strip())
        except Exception:
            dataset_rows = 0

    notebook_exists = os.path.exists(DEFAULT_NOTEBOOK_PATH)
    modelfile_exists = os.path.exists(DEFAULT_MODELFILE_PATH)

    persona_installed = False
    installed_names: list[str] = []
    if is_ollama_running():
        try:
            for item in list_installed_models():
                name = item.get("name", "") if isinstance(item, dict) else str(item)
                if name:
                    installed_names.append(name)
                    if name == DEFAULT_PERSONA_MODEL or name.startswith(f"{DEFAULT_PERSONA_MODEL}:"):
                        persona_installed = True
        except Exception:
            pass

    dataset_mtime = ""
    if dataset_exists:
        try:
            ts = os.path.getmtime(DEFAULT_DATASET_PATH)
            dataset_mtime = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
        except Exception:
            dataset_mtime = ""

    return {
        "finetune_dir": FINETUNE_DIR,
        "dataset_path": DEFAULT_DATASET_PATH,
        "dataset_exists": dataset_exists,
        "dataset_rows": dataset_rows,
        "dataset_mtime": dataset_mtime,
        "notebook_path": DEFAULT_NOTEBOOK_PATH,
        "notebook_exists": notebook_exists,
        "modelfile_path": DEFAULT_MODELFILE_PATH,
        "modelfile_exists": modelfile_exists,
        "persona_model": DEFAULT_PERSONA_MODEL,
        "persona_installed": persona_installed,
        "ollama_running": is_ollama_running(),
        "installed_models": installed_names,
    }
