from __future__ import annotations

import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32).reshape(1, 3, 1, 1)
CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32).reshape(1, 3, 1, 1)

PRESETS: dict[str, dict[str, Any]] = {
    "beauty": {
        "label": "美女 / 人像写真",
        "positive": [
            "a high quality real photo of a beautiful young woman",
            "portrait photography of a pretty Asian girl",
            "a real female selfie photo of a young woman",
            "a fashion portrait photography of a stylish woman",
            "a real cosplay photo of a pretty young woman",
        ],
        "negative": [
            "a computer screenshot of chat messages or text",
            "a funny internet meme sticker with text or panda face",
            "a photo of a man, boy, or male portrait",
            "a photo of food or meal on a table",
            "a photo of a cat or dog pet",
            "a landscape scenery or building without people",
            "a document, receipt, QR code, or chart",
            "a video game screenshot or software UI",
            "an anime cartoon illustration or 2D drawing",
            "a low resolution emoticon sticker",
        ],
    },
    "beauty_selfie": {
        "parent": "beauty",
        "label": "甜美自拍",
        "positive": [
            "a close-up smartphone selfie photo of a cute young Asian woman smiling",
            "a casual indoor selfie of a pretty girl looking at camera",
        ],
        "negative": [
            "a full body street fashion shot from far away",
            "an anime illustration or cartoon",
            "a computer screenshot of text or chat",
            "a photo of a man or male selfie",
            "a cosplay costume at convention",
            "a photo of food, pet, or landscape",
        ],
    },
    "beauty_fashion": {
        "parent": "beauty",
        "label": "街拍 / 穿搭",
        "positive": [
            "a full body street fashion photo of a stylish young woman wearing dress or outfit",
            "outdoor lifestyle fashion photography of a pretty woman standing",
        ],
        "negative": [
            "a close-up face selfie",
            "a computer screenshot of text",
            "an anime drawing",
            "a photo of a man",
            "a photo of food or pet",
        ],
    },
    "beauty_cosplay": {
        "parent": "beauty",
        "label": "Cosplay / 漫展",
        "positive": [
            "a real life cosplay photo of a young woman wearing anime costume or wig",
            "cosplayer girl portrait photo at anime convention",
        ],
        "negative": [
            "a 2D anime illustration drawing",
            "a computer screenshot of text or UI",
            "a photo of food, pet, or landscape",
            "a photo of a man",
            "a casual everyday T-shirt photo",
        ],
    },
    "beauty_hanfu": {
        "parent": "beauty",
        "label": "古风 / 汉服 / 旗袍",
        "positive": [
            "a pretty Asian woman wearing traditional Chinese hanfu dress or qipao cheongsam",
            "ancient Chinese style portrait photography of a young woman",
        ],
        "negative": [
            "a 2D anime illustration",
            "modern streetwear or T-shirt",
            "a computer screenshot of text",
            "a photo of food, pet, or man",
        ],
    },
    "beauty_jk": {
        "parent": "beauty",
        "label": "JK / 校园制服",
        "positive": [
            "a young Asian girl wearing Japanese JK school uniform sailor suit pleated skirt",
            "campus style portrait photo of a pretty female student in school uniform",
        ],
        "negative": [
            "a 2D anime illustration drawing",
            "a computer screenshot of text",
            "a photo of food, pet, or man",
            "traditional ancient hanfu dress",
        ],
    },
    "beauty_swim": {
        "parent": "beauty",
        "label": "泳装 / 海边度假",
        "positive": [
            "a young woman in swimsuit or summer beach dress at the seaside or swimming pool",
            "summer vacation beach portrait photo of a pretty woman",
        ],
        "negative": [
            "winter coat or heavy clothes",
            "a computer screenshot of text",
            "an anime drawing",
            "a photo of food, pet, or man",
        ],
    },
    "beauty_portrait": {
        "parent": "beauty",
        "label": "高清棚拍特写",
        "positive": [
            "professional studio portrait photography of a beautiful woman with bokeh background",
            "high resolution beauty editorial closeup portrait of a female model",
        ],
        "negative": [
            "a computer screenshot of text",
            "an anime illustration",
            "a funny internet meme",
            "a photo of a man",
            "a photo of food, pet, or video game",
        ],
    },
    "anime": {
        "label": "二次元 / 动漫插画",
        "positive": [
            "an anime illustration of a cute anime girl",
            "japanese manga or anime character artwork",
            "digital anime fanart illustration",
        ],
        "negative": [
            "a real life photograph of a person",
            "a computer screenshot of text or chat UI",
            "a photo of food or scenery",
            "a document or chart",
        ],
    },
    "anime_girl": {
        "parent": "anime",
        "label": "精绘立绘 / 壁纸",
        "positive": [
            "high detail digital anime illustration wallpaper of a beautiful anime girl",
            "gacha game character splash art illustration",
        ],
        "negative": [
            "a real life photograph",
            "a black and white manga comic page with speech bubbles",
            "a simple chibi sticker or meme",
            "a computer text screenshot",
        ],
    },
    "anime_chibi": {
        "parent": "anime",
        "label": "Q版 / 萌系头像",
        "positive": [
            "a cute chibi anime sticker drawing with big head",
            "a kawaii cartoon avatar icon illustration",
        ],
        "negative": [
            "a real life photograph",
            "a realistic landscape photo",
            "a computer text document screenshot",
            "a detailed full body anime wallpaper",
        ],
    },
    "anime_manga": {
        "parent": "anime",
        "label": "漫画分镜 / 条漫",
        "positive": [
            "a black and white japanese manga comic page with panels and speech bubbles",
            "a vertical comic strip webtoon panel with dialogue",
        ],
        "negative": [
            "a real life photograph of a person",
            "a colorful single anime wallpaper without panels",
            "a photo of food or scenery",
        ],
    },
    "anime_mecha": {
        "parent": "anime",
        "label": "机甲 / 科幻概念",
        "positive": [
            "an anime mecha robot gundam or sci-fi armored suit illustration",
            "futuristic cyberpunk sci-fi digital concept art",
        ],
        "negative": [
            "a real life portrait photograph",
            "a photo of food or pet",
            "a chat text screenshot",
        ],
    },
    "anime_scene": {
        "parent": "anime",
        "label": "二次元风景壁纸",
        "positive": [
            "a Makoto Shinkai style anime sky clouds sunset landscape background art",
            "scenic 2D anime environment illustration wallpaper without close-up face",
        ],
        "negative": [
            "a real life photograph",
            "a close-up anime character portrait",
            "a computer text screenshot",
        ],
    },
    "game": {
        "label": "游戏截图 / 战绩界面",
        "positive": [
            "a video game screenshot with HUD, health bar, or game menu",
            "PC or mobile game gameplay screenshot or scoreboard",
            "3D video game character scene screenshot",
        ],
        "negative": [
            "a real life portrait photograph of a person",
            "a photo of food or restaurant dish",
            "a chat app text message screenshot",
            "a real nature landscape photo",
            "a photo of a cat or dog",
        ],
    },
    "game_scoreboard": {
        "parent": "game",
        "label": "战绩结算 / 抽卡",
        "positive": [
            "a video game match result scoreboard, victory screen, or ranking table",
            "a mobile gacha game pull result screen showing items or cards",
        ],
        "negative": [
            "a real life photograph",
            "a chat conversation screenshot",
            "an open world scenery screenshot without tables",
        ],
    },
    "game_scene": {
        "parent": "game",
        "label": "实机画面 / 场景",
        "positive": [
            "a 3D video game in-game gameplay action scene screenshot",
            "a PC video game world environment screenshot",
        ],
        "negative": [
            "a real life portrait photo",
            "a text chat screenshot",
            "a document or spreadsheet",
        ],
    },
    "game_fps": {
        "parent": "game",
        "label": "射击 / FPS / 吃鸡",
        "positive": [
            "a first person shooter FPS video game screenshot with gun weapon crosshair HUD",
            "battle royale tactical shooter game screenshot",
        ],
        "negative": [
            "a real life portrait photo",
            "a chat text screenshot",
            "an anime character drawing",
            "a photo of food or pet",
        ],
    },
    "game_moba": {
        "parent": "game",
        "label": "MOBA / 策略 / 卡牌",
        "positive": [
            "a MOBA or RTS strategy video game top-down map battle screenshot with minimap",
            "a digital card game or chess strategy game board screenshot",
        ],
        "negative": [
            "a real life portrait photo",
            "a chat text screenshot",
            "a photo of food or scenery",
        ],
    },
    "meme": {
        "label": "梗图 / 沙雕表情包",
        "positive": [
            "a funny internet meme image with big caption text",
            "a cartoon reaction sticker or funny emoticon",
            "a humorous reaction meme picture",
        ],
        "negative": [
            "a clean real life portrait photography of a woman",
            "a natural landscape scenery photograph",
            "a photo of delicious food",
            "a software code editor or document screenshot",
        ],
    },
    "meme_panda": {
        "parent": "meme",
        "label": "熊猫头 / 简笔梗图",
        "positive": [
            "a black and white Chinese panda head reaction meme sticker with funny face",
            "a simple white background stick figure cartoon meme",
        ],
        "negative": [
            "a colorful real life photograph",
            "a detailed anime illustration",
            "a software UI screenshot",
        ],
    },
    "meme_caption": {
        "parent": "meme",
        "label": "带字吐槽反应图",
        "positive": [
            "a funny reaction photo or animal picture with humorous caption text",
            "a sarcastic internet meme image with subtitle text",
        ],
        "negative": [
            "a clean portrait photograph without text",
            "a natural landscape photo",
            "a code editor screenshot",
        ],
    },
    "meme_animal": {
        "parent": "meme",
        "label": "沙雕动物梗图",
        "positive": [
            "a funny cat or doge shiba inu meme reaction image",
            "humorous animal face meme sticker",
        ],
        "negative": [
            "a clean human portrait photograph",
            "a code editor screenshot",
            "a landscape photo",
        ],
    },
    "meme_celebrity": {
        "parent": "meme",
        "label": "影视 / 表情截屏梗",
        "positive": [
            "a funny movie TV show subtitle screenshot reaction meme",
            "a humorous celebrity expression screenshot with Chinese subtitle",
        ],
        "negative": [
            "a clean fashion portrait photo without subtitles",
            "a landscape photo",
            "a code editor screenshot",
        ],
    },
    "screenshot": {
        "label": "聊天截图 / 文字文档",
        "positive": [
            "a computer or phone screenshot of text, chat window, or software UI",
            "a photo of a document, code editor, table, or QR code",
        ],
        "negative": [
            "a real life portrait photo of a person",
            "a landscape nature photo",
            "a photo of food",
            "an anime character artwork",
        ],
    },
    "screen_chat": {
        "parent": "screenshot",
        "label": "聊天记录截屏",
        "positive": [
            "a phone or desktop screenshot of WeChat or QQ chat message bubbles",
            "an instant messaging conversation screenshot with avatars and text bubbles",
        ],
        "negative": [
            "a real life photo of a person or scenery",
            "a code editor or spreadsheet",
            "a video game screenshot",
        ],
    },
    "screen_code": {
        "parent": "screenshot",
        "label": "代码 / 工作界面",
        "positive": [
            "a computer screenshot of source code editor, terminal, IDE, or data table",
            "a screenshot of a document, slide presentation, or webpage article",
        ],
        "negative": [
            "a real life portrait photo",
            "a chat bubble conversation screenshot",
            "an anime illustration or meme",
        ],
    },
    "screen_qr": {
        "parent": "screenshot",
        "label": "二维码 / 收款码",
        "positive": [
            "a QR code image, payment scan code, or group invite QR code",
        ],
        "negative": [
            "a real life portrait photograph",
            "a landscape photo",
            "an anime illustration",
            "a long text chat screenshot",
        ],
    },
    "screen_order": {
        "parent": "screenshot",
        "label": "订单 / 快递 / 发票",
        "positive": [
            "a screenshot of an online shopping order, express delivery tracking, or payment bill",
            "an electronic receipt, bank transfer record, or invoice document",
        ],
        "negative": [
            "a real life portrait photograph",
            "a landscape photo",
            "an anime illustration",
            "a video game screenshot",
        ],
    },
    "screen_article": {
        "parent": "screenshot",
        "label": "帖子 / 长文 / 社媒",
        "positive": [
            "a mobile screenshot of a social media post, forum thread, or news article with text",
            "a webpage screenshot showing comments or blog post",
        ],
        "negative": [
            "a real life portrait photograph",
            "a landscape photo",
            "a video game screenshot",
        ],
    },
    "life_people": {
        "label": "生活合照 / 真人人像",
        "positive": [
            "a real life group photo of friends or family",
            "a casual everyday photograph of people outdoors or indoors",
        ],
        "negative": [
            "a computer screenshot of text or UI",
            "an anime cartoon illustration",
            "a funny internet meme with text",
            "a video game screenshot",
            "a photo of food without people",
        ],
    },
    "life_group": {
        "parent": "life_people",
        "label": "聚会 / 多人合照",
        "positive": [
            "a group photo of several friends, colleagues, or family members posing together",
            "dinner party or gathering group photograph of multiple people",
        ],
        "negative": [
            "a solo selfie of one person",
            "a computer screenshot of text",
            "an anime drawing",
        ],
    },
    "life_outdoor": {
        "parent": "life_people",
        "label": "旅行 / 户外生活照",
        "positive": [
            "an outdoor travel snapshot of a person visiting scenic spot, street, or park",
            "casual daytime lifestyle photo outdoors",
        ],
        "negative": [
            "a computer screenshot of text",
            "an anime illustration",
            "a studio indoor photo",
        ],
    },
    "pet": {
        "label": "萌宠 / 猫猫狗狗",
        "positive": [
            "a cute photo of a cat or kitten",
            "a cute photo of a dog or puppy",
        ],
        "negative": [
            "a photo of a person",
            "a computer screenshot of text",
            "a photo of food",
            "a landscape without animals",
        ],
    },
    "pet_cat": {
        "parent": "pet",
        "label": "猫猫",
        "positive": ["a cute photo of a cat or kitten"],
        "negative": ["a photo of a dog", "a photo of a person", "a screenshot of text", "a photo of food"],
    },
    "pet_dog": {
        "parent": "pet",
        "label": "狗狗",
        "positive": ["a cute photo of a dog or puppy"],
        "negative": ["a photo of a cat", "a photo of a person", "a screenshot of text", "a photo of food"],
    },
    "pet_other": {
        "parent": "pet",
        "label": "其他萌宠 / 动物",
        "positive": ["a cute photo of a rabbit, hamster, bird, duck, or small animal pet"],
        "negative": ["a photo of a cat or dog", "a photo of a person", "a screenshot of text"],
    },
    "food": {
        "label": "美食 / 餐饮",
        "positive": [
            "a delicious photo of food, meal, dessert, or restaurant dish",
            "a close-up photo of drinks, coffee, or snacks",
        ],
        "negative": [
            "a photo of a person",
            "a computer screenshot of text",
            "a landscape photo",
            "an anime illustration",
        ],
    },
    "food_meal": {
        "parent": "food",
        "label": "正餐 / 火锅烧烤",
        "positive": [
            "a photo of Chinese hotpot, barbecue BBQ, noodles, rice dish, or restaurant dinner meal",
        ],
        "negative": ["coffee cup or cake dessert", "a photo of a person", "a screenshot of text"],
    },
    "food_drink": {
        "parent": "food",
        "label": "奶茶 / 咖啡甜品",
        "positive": [
            "a photo of bubble tea, latte coffee cup, cake, ice cream, or pastry dessert",
        ],
        "negative": ["savory meat hotpot meal", "a photo of a person", "a screenshot of text"],
    },
    "food_snack": {
        "parent": "food",
        "label": "水果 / 零食",
        "positive": [
            "a photo of fresh fruit, packaged snacks, chips, or fruit platter",
        ],
        "negative": ["a photo of a person", "a screenshot of text", "hotpot dinner"],
    },
    "scenery": {
        "label": "风景 / 旅行建筑",
        "positive": [
            "a beautiful landscape photograph of mountains, sea, sky, or sunset",
            "travel photography of city skyline or architecture",
        ],
        "negative": [
            "a selfie portrait of a person",
            "a computer screenshot of text",
            "a photo of food",
            "an internet meme",
        ],
    },
    "scenery_nature": {
        "parent": "scenery",
        "label": "山水 / 日落天空",
        "positive": [
            "a natural landscape photo of mountains, ocean, clouds, sunset sky, or forest",
        ],
        "negative": ["city skyscrapers at night", "a photo of a person", "a screenshot of text"],
    },
    "scenery_city": {
        "parent": "scenery",
        "label": "城市夜景 / 建筑",
        "positive": [
            "city skyline night view, neon street buildings, bridge, or urban architecture photo",
        ],
        "negative": ["natural forest mountain without buildings", "a photo of a person", "a screenshot of text"],
    },
    "scenery_car": {
        "parent": "scenery",
        "label": "汽车 / 交通工具",
        "positive": [
            "a photo of a car, sports car, motorcycle, train, or airplane",
        ],
        "negative": ["a photo of a person portrait", "a photo of food", "a screenshot of text"],
    },
}

ZH_HINT_MAP = {
    "美女": "a photo of a beautiful young woman portrait",
    "小姐姐": "a photo of a pretty young Asian woman",
    "自拍": "a female selfie portrait photo",
    "写真": "fashion portrait photography of a young woman",
    "二次元": "an anime character illustration artwork",
    "动漫": "japanese anime illustration drawing",
    "猫": "a cute photo of a cat",
    "狗": "a cute photo of a dog",
    "宠物": "a cute photo of a pet animal",
    "美食": "a photo of delicious food dish",
    "风景": "a beautiful landscape scenery photograph",
    "截图": "a computer or phone screenshot of text UI",
    "游戏": "a video game screenshot",
    "发票": "a receipt or invoice document photo",
    "二维码": "a QR code image",
}


def _preprocess_image(path_str: str) -> np.ndarray | None:
    try:
        with Image.open(path_str) as im:
            im = im.convert("RGB")
            # Resize shorter edge to 224 then center crop 224x224 (standard CLIP)
            w, h = im.size
            if w <= 0 or h <= 0:
                return None
            scale = 224.0 / min(w, h)
            nw, nh = max(224, int(round(w * scale))), max(224, int(round(h * scale)))
            im = im.resize((nw, nh), Image.Resampling.BILINEAR)
            left = (nw - 224) // 2
            top = (nh - 224) // 2
            im = im.crop((left, top, left + 224, top + 224))
            arr = np.asarray(im, dtype=np.float32) / 255.0
            arr = arr.transpose(2, 0, 1)  # HWC -> CHW
            return arr
    except Exception:
        return None


class LocalAIClusterEngine:
    """Built-in offline CLIP ONNX embedding indexer & zero-shot visual clusterer."""

    def __init__(self, model_dir: Path, data_dir: Path) -> None:
        self.model_dir = model_dir
        self.data_dir = data_dir
        self.lock = threading.RLock()

        self._vision_sess = None
        self._text_sess = None
        self._tokenizer = None
        self._provider_name = "未加载"
        self._text_cache: dict[str, np.ndarray] = {}

        # Current account embedding store: media_key -> float16(512,)
        self._account_key = ""
        self._cache_path: Path | None = None
        self._failed_cache_path: Path | None = None
        self._embeddings: dict[str, np.ndarray] = {}
        self._failed_keys: set[str] = set()

        # Background indexing state
        self._running = False
        self._stop_flag = False
        self._total = 0
        self._done = 0
        self._skipped = 0
        self._failed = 0
        self._started_at = 0.0
        self._last_error = ""

    def is_model_ready(self) -> bool:
        return (
            (self.model_dir / "vision_model_quantized.onnx").is_file()
            and (self.model_dir / "text_model_quantized.onnx").is_file()
            and (self.model_dir / "tokenizer.json").is_file()
        )

    def _ensure_loaded(self) -> None:
        with self.lock:
            if self._vision_sess is not None and self._text_sess is not None:
                return
            if not self.is_model_ready():
                raise RuntimeError("内置 CLIP 模型文件缺失，请检查 models/clip-vit-base-patch32 目录")

            import onnxruntime as ort
            from tokenizers import Tokenizer

            raw_tok = Tokenizer.from_file(str(self.model_dir / "tokenizer.json"))
            self._tokenizer = raw_tok.compile() if hasattr(raw_tok, "compile") else raw_tok

            # Text encoder runs fast on CPU; vision encoder tries DirectML GPU first, falls back to CPU
            self._text_sess = ort.InferenceSession(
                str(self.model_dir / "text_model_quantized.onnx"),
                providers=["CPUExecutionProvider"],
            )

            vision_path = str(self.model_dir / "vision_model_quantized.onnx")
            self._vision_sess = ort.InferenceSession(
                vision_path,
                providers=["CPUExecutionProvider"],
            )
            self._provider_name = "CPU INT8 加速"

    def bind_account(self, account_dir: str) -> None:
        if not account_dir:
            return
        key = hashlib.md5(account_dir.lower().encode("utf-8")).hexdigest()[:12]
        uin = Path(account_dir).name
        safe_uin = "".join(ch for ch in uin if ch.isalnum() or ch in ("_", "-")) or "account"
        cache_path = self.data_dir / f"ai_embeddings_{safe_uin}_{key}.npz"
        failed_path = self.data_dir / f"ai_failed_{safe_uin}_{key}.json"

        with self.lock:
            if self._account_key == key:
                return
            self._stop_flag = True
            self._account_key = key
            self._cache_path = cache_path
            self._failed_cache_path = failed_path
            self._embeddings = {}
            self._failed_keys = set()
            if cache_path.is_file():
                try:
                    npz = np.load(cache_path, allow_pickle=False)
                    keys = npz["keys"]
                    vecs = npz["embeds"]
                    for k, v in zip(keys, vecs):
                        self._embeddings[str(k)] = v
                except Exception:
                    self._embeddings = {}
            if failed_path.is_file():
                try:
                    import json as _json

                    self._failed_keys = set(_json.loads(failed_path.read_text(encoding="utf-8")))
                except Exception:
                    self._failed_keys = set()

    def _save_cache_locked(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if self._cache_path and self._embeddings:
            keys = np.array(list(self._embeddings.keys()), dtype=str)
            vecs = np.stack(list(self._embeddings.values()), axis=0).astype(np.float16)
            tmp_path = self._cache_path.with_suffix(".tmp.npz")
            np.savez_compressed(tmp_path, keys=keys, embeds=vecs)
            tmp_path.replace(self._cache_path)
        if self._failed_cache_path and self._failed_keys:
            import json as _json

            self._failed_cache_path.write_text(
                _json.dumps(sorted(self._failed_keys), ensure_ascii=False),
                encoding="utf-8",
            )

    def encode_texts(self, prompts: list[str]) -> np.ndarray:
        self._ensure_loaded()
        out_vecs = []
        missing = [p for p in prompts if p not in self._text_cache]
        if missing:
            encs = self._tokenizer.encode_batch(missing)
            padded = []
            for e in encs:
                ids = list(e.ids)[:77]
                if len(ids) < 77:
                    ids.extend([49407] * (77 - len(ids)))
                padded.append(ids)
            input_ids = np.array(padded, dtype=np.int64)
            embeds = self._text_sess.run(None, {"input_ids": input_ids})[0].astype(np.float32)
            norms = np.linalg.norm(embeds, axis=1, keepdims=True) + 1e-8
            embeds = embeds / norms
            for p, v in zip(missing, embeds):
                self._text_cache[p] = v
        for p in prompts:
            out_vecs.append(self._text_cache[p])
        return np.stack(out_vecs, axis=0)

    def start_indexing(
        self, account_dir: str, items: list[dict[str, Any]], max_items: int = 0
    ) -> dict[str, Any]:
        self.bind_account(account_dir)
        with self.lock:
            if self._running:
                return self.status(items)
            # Resume cleanly: skip already embedded or previously unreadable keys
            work_list: list[tuple[str, str]] = []
            seen_keys: set[str] = set()
            for it in items:
                mk = it.get("media_key", "")
                if not mk or mk in seen_keys or mk in self._embeddings or mk in self._failed_keys:
                    continue
                img_path = it.get("thumb_path") or (it.get("path") if it.get("media_type") == "image" else "")
                if not img_path:
                    continue
                seen_keys.add(mk)
                work_list.append((mk, img_path))
                if max_items > 0 and len(work_list) >= max_items:
                    break

            self._running = True
            self._stop_flag = False
            self._total = len(work_list)
            self._done = 0
            self._skipped = len(self._embeddings)
            self._failed = 0
            self._started_at = time.time()
            self._last_error = ""

        if not work_list:
            with self.lock:
                self._running = False
            return self.status(items)

        t = threading.Thread(target=self._index_worker, args=(work_list,), daemon=True)
        t.start()
        return self.status(items)

    def stop_indexing(self) -> None:
        with self.lock:
            self._stop_flag = True

    def _index_worker(self, work_list: list[tuple[str, str]]) -> None:
        try:
            self._ensure_loaded()
        except Exception as exc:
            with self.lock:
                self._last_error = str(exc)
                self._running = False
            return

        batch_size = 16
        save_every = 64
        since_save = 0

        with ThreadPoolExecutor(max_workers=4) as pool:
            for i in range(0, len(work_list), batch_size):
                with self.lock:
                    if self._stop_flag:
                        break
                chunk = work_list[i : i + batch_size]
                paths = [p for _k, p in chunk]
                arrays = list(pool.map(_preprocess_image, paths))

                valid_keys: list[str] = []
                valid_arrs: list[np.ndarray] = []
                failed_keys_batch: list[str] = []
                for (mk, _p), arr in zip(chunk, arrays):
                    if arr is None:
                        failed_keys_batch.append(mk)
                    else:
                        valid_keys.append(mk)
                        valid_arrs.append(arr)

                if valid_arrs:
                    batch_np = (np.stack(valid_arrs, axis=0) - CLIP_MEAN) / CLIP_STD
                    embeds = self._vision_sess.run(None, {"pixel_values": batch_np})[0].astype(np.float32)
                    norms = np.linalg.norm(embeds, axis=1, keepdims=True) + 1e-8
                    embeds = (embeds / norms).astype(np.float16)

                    with self.lock:
                        for mk, vec in zip(valid_keys, embeds):
                            self._embeddings[mk] = vec
                        for fmk in failed_keys_batch:
                            self._failed_keys.add(fmk)
                        self._done += len(chunk)
                        self._failed += len(failed_keys_batch)
                        since_save += len(chunk)
                        if since_save >= save_every:
                            self._save_cache_locked()
                            since_save = 0
                else:
                    with self.lock:
                        for fmk in failed_keys_batch:
                            self._failed_keys.add(fmk)
                        self._done += len(chunk)
                        self._failed += len(failed_keys_batch)

        with self.lock:
            self._save_cache_locked()
            self._running = False

    def status(
        self, items: list[dict[str, Any]] | None = None, threshold: float = 0.65
    ) -> dict[str, Any]:
        with self.lock:
            total_indexable = 0
            indexed_in_current = 0
            if items is not None:
                seen = set()
                for it in items:
                    mk = it.get("media_key", "")
                    if not mk or mk in seen:
                        continue
                    img_path = it.get("thumb_path") or (it.get("path") if it.get("media_type") == "image" else "")
                    if not img_path:
                        continue
                    seen.add(mk)
                    total_indexable += 1
                    if mk in self._embeddings:
                        indexed_in_current += 1

            elapsed = max(0.01, time.time() - self._started_at) if self._started_at else 0.01
            speed = round(self._done / elapsed, 1) if self._running and self._done > 0 else 0.0
            eta = int((self._total - self._done) / speed) if speed > 0 else 0
            remaining_unindexed = max(0, total_indexable - indexed_in_current - len(self._failed_keys))

        preset_stats = self._compute_preset_counts(items or [], threshold=threshold)
        return {
            "model_ready": self.is_model_ready(),
            "provider": self._provider_name,
            "running": self._running,
            "done": self._done,
            "total": self._total,
            "failed": self._failed,
            "speed": speed,
            "eta_seconds": eta,
            "cached_total": len(self._embeddings),
            "indexed_in_current": indexed_in_current,
            "total_indexable": total_indexable,
            "remaining_unindexed": remaining_unindexed,
            "last_error": self._last_error,
            "presets": preset_stats,
        }

    def _compute_preset_counts(
        self, items: list[dict[str, Any]], threshold: float = 0.65
    ) -> list[dict[str, Any]]:
        """Fast vectorized count + total_bytes for every built-in AI preset."""
        with self.lock:
            vecs_list: list[np.ndarray] = []
            sizes_list: list[int] = []
            for it in items:
                vec = self._embeddings.get(it.get("media_key", ""))
                if vec is not None:
                    vecs_list.append(vec)
                    sizes_list.append(int(it.get("total_size", it.get("size", 0))))

        if not vecs_list or not self.is_model_ready():
            return [
                {
                    "id": k,
                    "parent": v.get("parent", ""),
                    "label": v["label"],
                    "count": 0,
                    "total_bytes": 0,
                }
                for k, v in PRESETS.items()
            ]

        mat = np.stack(vecs_list, axis=0).astype(np.float32)
        sizes_arr = np.array(sizes_list, dtype=np.int64)
        out: list[dict[str, Any]] = []
        for pid, spec in PRESETS.items():
            try:
                pos_vecs = self.encode_texts(spec["positive"])
                neg_vecs = self.encode_texts(spec["negative"])
                pos_best = np.max(mat @ pos_vecs.T, axis=1)
                neg_best = np.max(mat @ neg_vecs.T, axis=1)
                diff = np.clip((pos_best - neg_best) * 45.0, -20.0, 20.0)
                probs = 1.0 / (1.0 + np.exp(-diff))
                probs = np.where(pos_best >= 0.20, probs, probs * 0.5)
                mask = probs >= threshold
                out.append({
                    "id": pid,
                    "parent": spec.get("parent", ""),
                    "label": spec["label"],
                    "count": int(mask.sum()),
                    "total_bytes": int(sizes_arr[mask].sum()),
                })
            except Exception:
                out.append({
                    "id": pid,
                    "parent": spec.get("parent", ""),
                    "label": spec["label"],
                    "count": 0,
                    "total_bytes": 0,
                })
        return out

    def query(
        self,
        items: list[dict[str, Any]],
        preset: str = "beauty",
        custom_query: str = "",
        threshold: float = 0.65,
        sort_by: str = "score_desc",
        media_type: str = "all",
        only_fav: bool = False,
        min_kb: float = 0.0,
        favorites: set[str] | None = None,
        page: int = 1,
        page_size: int = 60,
    ) -> dict[str, Any]:
        cq = custom_query.strip()
        if cq:
            mapped = ZH_HINT_MAP.get(cq, cq)
            pos_prompts = [f"a photo of {mapped}", mapped]
            neg_prompts = PRESETS["beauty"]["negative"]
            active_label = f"自定义：{cq}"
        else:
            spec = PRESETS.get(preset, PRESETS["beauty"])
            pos_prompts = spec["positive"]
            neg_prompts = spec["negative"]
            active_label = spec["label"]

        pos_vecs = self.encode_texts(pos_prompts)  # [P, 512]
        neg_vecs = self.encode_texts(neg_prompts)  # [N, 512]

        with self.lock:
            matched_items: list[dict[str, Any]] = []
            keys_list: list[str] = []
            vecs_list: list[np.ndarray] = []
            for it in items:
                mk = it.get("media_key", "")
                vec = self._embeddings.get(mk)
                if vec is not None:
                    matched_items.append(it)
                    keys_list.append(mk)
                    vecs_list.append(vec)

        if not vecs_list:
            return {
                "label": active_label,
                "indexed_count": 0,
                "total": 0,
                "total_bytes": 0,
                "page": page,
                "page_size": page_size,
                "items": [],
                "all_ids": [],
            }

        mat = np.stack(vecs_list, axis=0).astype(np.float32)  # [M, 512]
        pos_sim = mat @ pos_vecs.T  # [M, P]
        neg_sim = mat @ neg_vecs.T  # [M, N]

        # Standard binary margin scoring: strongest positive vs strongest competing negative
        pos_best = np.max(pos_sim, axis=1)  # [M]
        neg_best = np.max(neg_sim, axis=1)  # [M]
        diff = np.clip((pos_best - neg_best) * 45.0, -20.0, 20.0)
        probs = 1.0 / (1.0 + np.exp(-diff))
        # Suppress low-absolute-similarity noise (e.g. blank or corrupted images)
        probs = np.where(pos_best >= 0.20, probs, probs * 0.5)

        hits: list[tuple[float, dict[str, Any]]] = []
        fav_set = favorites or set()
        min_bytes = int(min_kb * 1024)
        for score, it in zip(probs, matched_items):
            sc = float(score)
            if sc < threshold:
                continue
            if media_type != "all" and it.get("media_type") != media_type:
                continue
            if only_fav and it.get("media_key") not in fav_set:
                continue
            if min_bytes > 0 and it.get("total_size", it.get("size", 0)) < min_bytes:
                continue
            hits.append((sc, it))

        if sort_by == "score_asc":
            hits.sort(key=lambda x: x[0])
        elif sort_by == "size_desc":
            hits.sort(key=lambda x: (x[1].get("total_size", 0), x[0]), reverse=True)
        elif sort_by == "size_asc":
            hits.sort(key=lambda x: (x[1].get("total_size", 0), -x[0]))
        elif sort_by == "time_desc":
            hits.sort(key=lambda x: (x[1].get("mtime", 0.0), x[0]), reverse=True)
        elif sort_by == "time_asc":
            hits.sort(key=lambda x: (x[1].get("mtime", 0.0), -x[0]))
        elif sort_by == "ext_asc":
            hits.sort(key=lambda x: (x[1].get("ext", ""), -x[0]))
        else:
            hits.sort(key=lambda x: x[0], reverse=True)
        total = len(hits)
        total_bytes = sum(it.get("total_size", 0) for _sc, it in hits)
        start = (page - 1) * page_size
        page_items = []
        for sc, it in hits[start : start + page_size]:
            d = dict(it)
            d["ai_score"] = round(sc * 100, 1)
            page_items.append(d)

        return {
            "label": active_label,
            "indexed_count": len(matched_items),
            "total": total,
            "total_bytes": total_bytes,
            "page": page,
            "page_size": page_size,
            "items": page_items,
            "all_ids": [it["id"] for _sc, it in hits],
        }
