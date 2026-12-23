from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32).reshape(1, 3, 1, 1)
CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32).reshape(1, 3, 1, 1)

COMMON_NEG_NO_TEXT = [
    "a computer screenshot of chat messages or text",
    "a funny internet meme sticker with text or panda face",
    "a document, receipt, QR code, or chart",
    "a video game screenshot or software UI",
]

PRESETS: dict[str, dict[str, Any]] = {
    # ==================== 1. 人像写真 (12 子分支) ====================
    "beauty": {
        "label": "人像写真",
        "positive": [
            "a high quality real photo of a beautiful young woman",
            "portrait photography of a pretty Asian girl",
            "a real female selfie photo of a young woman",
            "a fashion portrait photography of a stylish woman",
            "a real cosplay photo of a pretty young woman",
        ],
        "negative": [
            *COMMON_NEG_NO_TEXT,
            "a photo of a man, boy, or male portrait",
            "a photo of food or meal on a table",
            "a photo of a cat or dog pet",
            "a landscape scenery or building without people",
            "an anime cartoon illustration or 2D drawing",
            "a low resolution emoticon sticker",
        ],
    },
    "beauty_selfie": {
        "parent": "beauty",
        "label": "人像自拍",
        "positive": [
            "a close-up smartphone selfie photo of a cute young Asian woman smiling",
            "a casual indoor selfie of a pretty girl looking at camera",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "a full body street shot from far away", "an anime illustration", "a photo of a man", "a cosplay costume", "a photo of food or pet"],
    },
    "beauty_closeup": {
        "parent": "beauty",
        "label": "怼脸特写 / 妆容",
        "positive": [
            "extreme closeup beauty face portrait of a pretty young woman showing makeup eyes and lips",
            "macro beauty skincare or makeup portrait of a female face",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "a full body standing photo", "an anime drawing", "a photo of a man", "a landscape photo"],
    },
    "beauty_fashion": {
        "parent": "beauty",
        "label": "街拍 / 时尚穿搭",
        "positive": [
            "a full body street fashion photo of a stylish young woman wearing trendy outfit",
            "outdoor urban street style photography of a pretty woman standing",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "a close-up face selfie", "an anime drawing", "a photo of a man", "a photo of food or pet"],
    },
    "beauty_dress": {
        "parent": "beauty",
        "label": "连衣裙 / 晚礼服",
        "positive": [
            "a pretty woman wearing an elegant evening gown, wedding dress, or long floral dress",
            "graceful portrait photo of a young woman in white or black dress",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "sportswear or gym clothes", "an anime drawing", "a photo of a man", "a photo of food"],
    },
    "beauty_cosplay": {
        "parent": "beauty",
        "label": "Cosplay / 漫展",
        "positive": [
            "a real life cosplay photo of a young woman wearing colorful anime costume and wig",
            "cosplayer girl portrait photo at anime convention",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "a 2D anime illustration drawing", "a casual everyday T-shirt photo", "a photo of food or pet", "a photo of a man"],
    },
    "beauty_hanfu": {
        "parent": "beauty",
        "label": "古风 / 汉服 / 旗袍",
        "positive": [
            "a pretty Asian woman wearing traditional Chinese hanfu dress or qipao cheongsam",
            "ancient Chinese style portrait photography of a young woman with hairpin",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "a 2D anime illustration", "modern streetwear or jeans", "a photo of food, pet, or man"],
    },
    "beauty_jk": {
        "parent": "beauty",
        "label": "JK / 校园制服",
        "positive": [
            "a young Asian girl wearing Japanese JK school uniform sailor suit pleated skirt",
            "campus style portrait photo of a pretty female student in school uniform",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "a 2D anime illustration drawing", "traditional ancient hanfu dress", "a photo of food, pet, or man"],
    },
    "beauty_maid": {
        "parent": "beauty",
        "label": "洛丽塔 / 女仆装",
        "positive": [
            "a cute young girl wearing frilly Lolita fashion dress, lace bonnet, or maid outfit",
            "sweet gothic lolita portrait photography of a young Asian woman",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "a 2D anime illustration drawing", "sportswear or casual jeans", "a photo of a man"],
    },
    "beauty_sport": {
        "parent": "beauty",
        "label": "运动 / 瑜伽 / 健身",
        "positive": [
            "a fit young woman in sportswear, yoga leggings, or gym workout outfit",
            "athletic female fitness or tennis running portrait photo",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "evening gown or hanfu dress", "an anime illustration", "a photo of a man", "a photo of food"],
    },
    "beauty_swim": {
        "parent": "beauty",
        "label": "泳装 / 海边度假",
        "positive": [
            "a young woman in swimsuit bikini or summer beach dress at seaside or swimming pool",
            "summer vacation beach portrait photo of a pretty woman",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "winter coat or heavy clothes", "an anime drawing", "a photo of food, pet, or man"],
    },
    "beauty_night": {
        "parent": "beauty",
        "label": "夜景 / 氛围感人像",
        "positive": [
            "nighttime portrait photography of a pretty woman with neon city lights bokeh",
            "moody warm cafe or evening street flash portrait of a young woman",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "bright daytime white studio", "an anime drawing", "a photo of a man", "a landscape without people"],
    },
    "beauty_portrait": {
        "parent": "beauty",
        "label": "高清棚拍 / 杂志风",
        "positive": [
            "professional studio editorial portrait photography of a beautiful female model",
            "high resolution fashion magazine portrait of a young woman with clean lighting",
        ],
        "negative": [*COMMON_NEG_NO_TEXT, "an anime illustration", "a photo of a man", "a photo of food or pet"],
    },

    # ==================== 2. 二次元 / 动漫插画 (9 子分支) ====================
    "anime": {
        "label": "二次元 / 动漫插画",
        "positive": [
            "an anime illustration of a cute anime girl",
            "japanese manga or anime character artwork",
            "digital anime fanart illustration",
        ],
        "negative": ["a real life photograph of a person", "a computer screenshot of text or chat UI", "a photo of food or scenery", "a document or chart"],
    },
    "anime_girl": {
        "parent": "anime",
        "label": "精绘立绘 / 壁纸",
        "positive": [
            "high detail digital anime illustration wallpaper of a beautiful anime girl",
            "gacha game character splash art illustration",
        ],
        "negative": ["a real life photograph", "a black and white manga comic page", "a simple chibi sticker", "a computer text screenshot"],
    },
    "anime_couple": {
        "parent": "anime",
        "label": "双人 / CP 互动",
        "positive": [
            "an anime illustration of two anime characters together, couple or two anime girls",
            "romantic or friendly duo anime fanart drawing",
        ],
        "negative": ["a real life photograph", "a solo single character portrait", "a computer text screenshot", "a landscape without characters"],
    },
    "anime_chibi": {
        "parent": "anime",
        "label": "Q版 / 萌系头像",
        "positive": [
            "a cute chibi anime sticker drawing with big head",
            "a kawaii cartoon avatar icon illustration",
        ],
        "negative": ["a real life photograph", "a realistic landscape photo", "a computer text document screenshot", "a detailed full body anime wallpaper"],
    },
    "anime_manga": {
        "parent": "anime",
        "label": "黑白漫画 / 分镜",
        "positive": [
            "a black and white japanese manga comic page with ink panels and speech bubbles",
            "monochrome manga lineart comic panel",
        ],
        "negative": ["a real life photograph", "a colorful full-color anime wallpaper", "a photo of food or scenery"],
    },
    "anime_color_comic": {
        "parent": "anime",
        "label": "彩色条漫 / 四格",
        "positive": [
            "a colorful webtoon comic strip or four-panel yonkoma manga with dialogue bubbles",
            "full color comic panels illustration telling a story",
        ],
        "negative": ["a real life photograph", "a monochrome black and white manga", "a single wallpaper without panels"],
    },
    "anime_mecha": {
        "parent": "anime",
        "label": "机甲 / 机娘 / 科幻",
        "positive": [
            "an anime mecha robot gundam or sci-fi armored mecha girl illustration",
            "futuristic cyberpunk sci-fi digital concept art",
        ],
        "negative": ["a real life portrait photograph", "a photo of food or pet", "a chat text screenshot"],
    },
    "anime_fantasy": {
        "parent": "anime",
        "label": "奇幻 / 魔法 / 武器",
        "positive": [
            "fantasy anime illustration with sword, magic spells, wings, or medieval armor",
            "epic RPG fantasy character art with glowing effects",
        ],
        "negative": ["a real life photograph", "modern school uniform", "a chat text screenshot", "a photo of food"],
    },
    "anime_scene": {
        "parent": "anime",
        "label": "二次元风景壁纸",
        "positive": [
            "a Makoto Shinkai style anime sky clouds sunset landscape background art",
            "scenic 2D anime environment illustration wallpaper without close-up face",
        ],
        "negative": ["a real life photograph", "a close-up anime character portrait", "a computer text screenshot"],
    },
    "anime_3d": {
        "parent": "anime",
        "label": "3D CG / 渲染建模",
        "positive": [
            "a 3D CG rendered stylized character model, Blender or Unreal Engine 3D art",
            "glossy 3D anime figurine or MMD 3D rendered scene",
        ],
        "negative": ["a flat 2D hand-drawn manga sketch", "a chat text screenshot", "a real life documentary photo"],
    },

    # ==================== 3. 游戏截图 / 战绩界面 (7 子分支) ====================
    "game": {
        "label": "游戏截图 / 战绩界面",
        "positive": [
            "a video game screenshot with HUD, health bar, or game menu",
            "PC or mobile game gameplay screenshot or scoreboard",
            "3D video game character scene screenshot",
        ],
        "negative": ["a real life portrait photograph of a person", "a photo of food", "a chat app text message screenshot", "a real nature landscape photo", "a photo of a cat or dog"],
    },
    "game_scoreboard": {
        "parent": "game",
        "label": "战绩结算 / 排行榜",
        "positive": ["a video game match result scoreboard, MVP victory screen, or KDA stats table"],
        "negative": ["a real life photograph", "a chat conversation screenshot", "an open world scenery screenshot without tables"],
    },
    "game_gacha": {
        "parent": "game",
        "label": "抽卡 / 十连出货",
        "positive": ["a mobile gacha game 10-pull wish result screen showing SSR rare characters or golden glow"],
        "negative": ["a real life photograph", "a chat conversation screenshot", "a code editor screenshot"],
    },
    "game_inventory": {
        "parent": "game",
        "label": "背包 / 装备属性",
        "positive": ["an RPG video game inventory grid, equipment stats panel, skill tree, or item tooltip UI"],
        "negative": ["a real life photograph", "a chat conversation screenshot", "a natural landscape photo"],
    },
    "game_scene": {
        "parent": "game",
        "label": "3D 实机 / 战斗画面",
        "positive": ["a 3D video game in-game gameplay action battle scene screenshot", "a PC open world video game environment screenshot"],
        "negative": ["a real life portrait photo", "a text chat screenshot", "a spreadsheet table"],
    },
    "game_fps": {
        "parent": "game",
        "label": "射击 / FPS / 吃鸡",
        "positive": ["a first person shooter FPS video game screenshot with gun weapon crosshair HUD", "battle royale tactical shooter game screenshot"],
        "negative": ["a real life portrait photo", "a chat text screenshot", "an anime character drawing", "a photo of food or pet"],
    },
    "game_moba": {
        "parent": "game",
        "label": "MOBA / 策略 / RTS",
        "positive": ["a MOBA or RTS strategy video game top-down map battle screenshot with minimap", "a digital card game or auto-chess board screenshot"],
        "negative": ["a real life portrait photo", "a chat text screenshot", "a photo of food or scenery"],
    },
    "game_pixel": {
        "parent": "game",
        "label": "像素 / 复古 / 独立",
        "positive": ["a retro 2D pixel art indie video game screenshot", "16-bit pixel sprite game screen"],
        "negative": ["a real life photograph", "a realistic 3D game", "a chat text screenshot"],
    },

    # ==================== 4. 梗图 / 沙雕表情包 (6 子分支) ====================
    "meme": {
        "label": "梗图 / 沙雕表情包",
        "positive": ["a funny internet meme image with big caption text", "a cartoon reaction sticker or funny emoticon", "a humorous reaction meme picture"],
        "negative": ["a clean real life portrait photography of a woman", "a natural landscape scenery photograph", "a photo of delicious food", "a software code editor screenshot"],
    },
    "meme_panda": {
        "parent": "meme",
        "label": "熊猫头 / 蘑菇头",
        "positive": ["a black and white Chinese panda head reaction meme sticker with funny face", "a simple white background mushroom head emoticon"],
        "negative": ["a colorful real life photograph", "a detailed anime illustration", "a software UI screenshot"],
    },
    "meme_caption": {
        "parent": "meme",
        "label": "带字吐槽反应图",
        "positive": ["a funny reaction image with big humorous Chinese or English caption text", "a sarcastic internet meme image with subtitle text"],
        "negative": ["a clean portrait photograph without text", "a natural landscape photo", "a code editor screenshot"],
    },
    "meme_animal": {
        "parent": "meme",
        "label": "沙雕猫狗动物梗",
        "positive": ["a funny cat or doge shiba inu meme reaction image", "humorous animal face meme sticker"],
        "negative": ["a clean human portrait photograph", "a code editor screenshot", "a landscape photo"],
    },
    "meme_celebrity": {
        "parent": "meme",
        "label": "影视 / 字幕截屏梗",
        "positive": ["a funny movie or TV drama subtitle screenshot reaction meme", "a humorous actor expression screenshot with subtitles"],
        "negative": ["a clean fashion portrait photo without subtitles", "a landscape photo", "a code editor screenshot"],
    },
    "meme_cartoon": {
        "parent": "meme",
        "label": "简笔画 / 抽象涂鸦",
        "positive": ["a simple hand-drawn MS paint doodle stick figure cartoon meme", "abstract minimalist funny line drawing sticker"],
        "negative": ["a real life photograph", "a detailed anime wallpaper", "a software UI screenshot"],
    },
    "meme_blessing": {
        "parent": "meme",
        "label": "早安 / 节日祝福图",
        "positive": ["a colorful Chinese good morning greeting card image with flowers, lotus, or festival blessing text"],
        "negative": ["a dark code editor screenshot", "a video game screenshot", "a real life selfie portrait"],
    },

    # ==================== 5. 聊天截图 / 工作文档 (8 子分支) ====================
    "screenshot": {
        "label": "聊天截图 / 工作文档",
        "positive": ["a computer or phone screenshot of text, chat window, or software UI", "a photo of a document, code editor, table, or QR code"],
        "negative": ["a real life portrait photo of a person", "a landscape nature photo", "a photo of food", "an anime character artwork"],
    },
    "screen_chat": {
        "parent": "screenshot",
        "label": "微信 / QQ 聊天截屏",
        "positive": ["a phone or desktop screenshot of WeChat or QQ chat message bubbles", "an instant messaging conversation screenshot with avatars and text bubbles"],
        "negative": ["a real life photo of a person or scenery", "a code editor or spreadsheet", "a video game screenshot"],
    },
    "screen_code": {
        "parent": "screenshot",
        "label": "代码 / 终端 / IDE",
        "positive": ["a computer screenshot of programming source code editor, terminal console, or IDE", "syntax highlighted code on dark or light screen"],
        "negative": ["a real life portrait photo", "a chat bubble conversation screenshot", "an anime illustration or meme"],
    },
    "screen_chart": {
        "parent": "screenshot",
        "label": "表格 / 图表 / PPT",
        "positive": ["a screenshot of Excel spreadsheet table, data chart graph, stock candlestick chart, or PowerPoint slide"],
        "negative": ["a real life portrait photo", "a chat bubble screenshot", "a video game screenshot"],
    },
    "screen_qr": {
        "parent": "screenshot",
        "label": "二维码 / 收款码",
        "positive": ["a QR code image, payment scan code, or group invite QR code"],
        "negative": ["a real life portrait photograph", "a landscape photo", "an anime illustration", "a long text chat screenshot"],
    },
    "screen_order": {
        "parent": "screenshot",
        "label": "订单 / 快递 / 账单",
        "positive": ["a screenshot of an online shopping order, express delivery tracking, or payment bill", "an electronic receipt, bank transfer record, or invoice document"],
        "negative": ["a real life portrait photograph", "a landscape photo", "an anime illustration", "a video game screenshot"],
    },
    "screen_article": {
        "parent": "screenshot",
        "label": "帖子 / 微博 / 长文",
        "positive": ["a mobile screenshot of a social media post, forum thread, comment section, or news article"],
        "negative": ["a real life portrait photograph", "a landscape photo", "a video game screenshot", "a code editor"],
    },
    "screen_music": {
        "parent": "screenshot",
        "label": "音乐播放 / 歌单",
        "positive": ["a phone screenshot of a music player app showing album cover, lyrics, or playlist"],
        "negative": ["a real life portrait photograph", "a code editor screenshot", "a spreadsheet table"],
    },
    "screen_map": {
        "parent": "screenshot",
        "label": "地图 / 导航 / 定位",
        "positive": ["a screenshot of a digital navigation map, GPS route, street map, or location pin"],
        "negative": ["a real life portrait photograph", "a chat bubble screenshot", "an anime illustration"],
    },

    # ==================== 6. 生活合照 / 真人人像 (5 子分支) ====================
    "life_people": {
        "label": "生活合照 / 真人人像",
        "positive": ["a real life group photo of friends or family", "a casual everyday photograph of people outdoors or indoors"],
        "negative": [*COMMON_NEG_NO_TEXT, "an anime cartoon illustration", "a photo of food without people"],
    },
    "life_group": {
        "parent": "life_people",
        "label": "聚会 / 多人合照",
        "positive": ["a group photo of several friends, colleagues, or family members posing together", "dinner party or gathering group photograph of multiple people"],
        "negative": [*COMMON_NEG_NO_TEXT, "a solo close-up selfie of one person", "an anime drawing"],
    },
    "life_outdoor": {
        "parent": "life_people",
        "label": "旅行 / 户外生活照",
        "positive": ["an outdoor travel snapshot of a person visiting scenic spot, street, or park", "casual daytime lifestyle photo outdoors"],
        "negative": [*COMMON_NEG_NO_TEXT, "an anime illustration", "a studio indoor photo"],
    },
    "life_male": {
        "parent": "life_people",
        "label": "男性人像 / 自拍",
        "positive": ["a real life photo or selfie of a man or young guy", "male portrait photography"],
        "negative": [*COMMON_NEG_NO_TEXT, "a photo of a woman or girl", "an anime illustration"],
    },
    "life_kid": {
        "parent": "life_people",
        "label": "萌娃 / 儿童照片",
        "positive": ["a cute real life photograph of a baby, toddler, or young child smiling"],
        "negative": [*COMMON_NEG_NO_TEXT, "an adult fashion model", "an anime illustration"],
    },
    "life_id": {
        "parent": "life_people",
        "label": "证件 / 证照 / 卡片",
        "positive": ["a photo of an ID card, passport, driver license, certificate, or blue/red background ID headshot"],
        "negative": ["a casual outdoor travel photo", "an anime illustration", "a photo of food"],
    },

    # ==================== 7. 萌宠 / 动物 (5 子分支) ====================
    "pet": {
        "label": "萌宠 / 动物",
        "positive": ["a cute photo of a cat or kitten", "a cute photo of a dog or puppy", "an adorable animal photograph"],
        "negative": ["a photo of a person", "a computer screenshot of text", "a photo of food", "a landscape without animals"],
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
    "pet_bird": {
        "parent": "pet",
        "label": "鸟类 / 鹦鹉 / 鸭鸭",
        "positive": ["a photo of a cute bird, parrot, duck, penguin, or owl"],
        "negative": ["a photo of a cat or dog", "a photo of a person", "a screenshot of text"],
    },
    "pet_small": {
        "parent": "pet",
        "label": "仓鼠 / 兔子 / 小宠",
        "positive": ["a cute photo of a rabbit, bunny, hamster, guinea pig, or capybara"],
        "negative": ["a photo of a cat or dog", "a photo of a person", "a screenshot of text"],
    },
    "pet_wild": {
        "parent": "pet",
        "label": "野生 / 海洋动物",
        "positive": ["a wildlife photo of a panda, fox, tiger, deer, fish, dolphin, or zoo animal"],
        "negative": ["a photo of a person", "a screenshot of text", "a photo of food"],
    },

    # ==================== 8. 美食 / 餐饮 (5 子分支) ====================
    "food": {
        "label": "美食 / 餐饮",
        "positive": ["a delicious photo of food, meal, dessert, or restaurant dish", "a close-up photo of drinks, coffee, or snacks"],
        "negative": ["a photo of a person", "a computer screenshot of text", "a landscape photo", "an anime illustration"],
    },
    "food_hotpot": {
        "parent": "food",
        "label": "火锅 / 烧烤 / 串串",
        "positive": ["a photo of Chinese hotpot, spicy skewers, grilled meat barbecue BBQ on table"],
        "negative": ["coffee cup or cake dessert", "a photo of a person", "a screenshot of text"],
    },
    "food_chinese": {
        "parent": "food",
        "label": "中餐 / 面食 / 快餐",
        "positive": ["a photo of Chinese stir-fry dishes, noodles, dumplings, fried rice, or bento meal"],
        "negative": ["coffee cup or ice cream", "a photo of a person", "a screenshot of text"],
    },
    "food_western": {
        "parent": "food",
        "label": "西餐 / 汉堡 / 日料",
        "positive": ["a photo of steak, pizza, burger, pasta, sushi, sashimi, or Japanese ramen"],
        "negative": ["a photo of a person", "a screenshot of text", "a landscape photo"],
    },
    "food_drink": {
        "parent": "food",
        "label": "奶茶 / 咖啡 / 甜品",
        "positive": ["a photo of bubble milk tea, latte coffee cup, cake, ice cream, or pastry dessert"],
        "negative": ["savory meat hotpot meal", "a photo of a person", "a screenshot of text"],
    },
    "food_snack": {
        "parent": "food",
        "label": "水果 / 零食 / 烘焙",
        "positive": ["a photo of fresh fruit platter, strawberries, packaged snacks, bread, or cookies"],
        "negative": ["a photo of a person", "a screenshot of text", "hotpot dinner"],
    },

    # ==================== 9. 风景 / 建筑 / 交通 (5 子分支) ====================
    "scenery": {
        "label": "风景 / 建筑 / 交通",
        "positive": ["a beautiful landscape photograph of mountains, sea, sky, or sunset", "travel photography of city skyline or architecture"],
        "negative": ["a selfie portrait of a person", "a computer screenshot of text", "a photo of food", "an internet meme"],
    },
    "scenery_nature": {
        "parent": "scenery",
        "label": "山水 / 森林 / 草原",
        "positive": ["a natural landscape photo of mountains, green forest, valley, snow peaks, or grassland"],
        "negative": ["city skyscrapers at night", "a photo of a person", "a screenshot of text"],
    },
    "scenery_sky": {
        "parent": "scenery",
        "label": "日落 / 晚霞 / 星空",
        "positive": ["a scenic photo of colorful sunset sky, dramatic clouds, rainbow, moon, or starry night sky"],
        "negative": ["indoor room", "a photo of a person", "a screenshot of text"],
    },
    "scenery_sea": {
        "parent": "scenery",
        "label": "海边 / 沙滩 / 湖泊",
        "positive": ["a scenic photo of ocean waves, blue sea, sandy beach, island coast, or calm lake"],
        "negative": ["indoor office", "a photo of a person selfie", "a screenshot of text"],
    },
    "scenery_city": {
        "parent": "scenery",
        "label": "城市夜景 / 建筑",
        "positive": ["city skyline night view, neon street buildings, bridge, or historic architecture photo"],
        "negative": ["natural forest without buildings", "a photo of a person", "a screenshot of text"],
    },
    "scenery_car": {
        "parent": "scenery",
        "label": "汽车 / 摩托 / 飞机",
        "positive": ["a photo of a car, sports car, motorcycle, high-speed train, or airplane"],
        "negative": ["a photo of a person portrait", "a photo of food", "a screenshot of text"],
    },

    # ==================== 10. 数码 / 手办 / 好物 (4 子分支) ====================
    "goods": {
        "label": "数码 / 手办 / 好物",
        "positive": [
            "a photo of computer hardware, mechanical keyboard, graphics card, smartphone, or camera gear",
            "a photo of anime figure statue, Gundam plastic model kit, or collectible merchandise",
        ],
        "negative": ["a selfie portrait of a person", "a computer text chat screenshot", "a landscape nature photo", "a photo of food"],
    },
    "goods_pc": {
        "parent": "goods",
        "label": "电脑 / 显卡 / 桌面外设",
        "positive": ["a photo of a PC gaming desk setup, RGB computer case, GPU graphics card, mechanical keyboard, or mouse"],
        "negative": ["a real life portrait photo", "a photo of food", "a chat screenshot"],
    },
    "goods_phone": {
        "parent": "goods",
        "label": "手机 / 相机 / 数码",
        "positive": ["a product photo of a smartphone, camera lens, tablet, headphones, or smartwatch"],
        "negative": ["a real life portrait photo", "a photo of food", "a chat screenshot"],
    },
    "goods_figure": {
        "parent": "goods",
        "label": "手办 / 模型 / 谷子",
        "positive": ["a real photo of an anime PVC figure, Gundam model kit, Lego set, or plush toy collectible on shelf"],
        "negative": ["a 2D flat anime drawing", "a real life human portrait", "a chat text screenshot"],
    },
    "goods_cloth": {
        "parent": "goods",
        "label": "球鞋 / 包包 / 商品种草",
        "positive": ["a product photo of sneakers, shoes, handbag, cosmetics, perfume bottle, or clothing item"],
        "negative": ["a chat text screenshot", "a video game screenshot", "a landscape photo"],
    },
}

ZH_HINT_MAP = {
    "人像": "a photo of a portrait photography",
    "自拍": "a portrait selfie photo",
    "写真": "fashion portrait photography of a young woman",
    "汉服": "a pretty Asian woman wearing traditional Chinese hanfu dress",
    "旗袍": "a pretty Asian woman wearing qipao cheongsam dress",
    "女仆": "a cute girl wearing maid outfit or lolita dress",
    "泳装": "a young woman in swimsuit at the beach",
    "二次元": "an anime character illustration artwork",
    "动漫": "japanese anime illustration drawing",
    "手办": "a real photo of an anime PVC figure collectible",
    "猫": "a cute photo of a cat",
    "狗": "a cute photo of a dog",
    "宠物": "a cute photo of a pet animal",
    "美食": "a photo of delicious food dish",
    "火锅": "a photo of Chinese hotpot meal",
    "奶茶": "a photo of bubble milk tea drink",
    "风景": "a beautiful landscape scenery photograph",
    "夜景": "city skyline night view neon lights",
    "汽车": "a photo of a sports car or automobile",
    "显卡": "a photo of a PC graphics card or computer hardware",
    "键盘": "a photo of a mechanical keyboard desk setup",
    "截图": "a computer or phone screenshot of text UI",
    "游戏": "a video game screenshot",
    "发票": "a receipt or invoice document photo",
    "二维码": "a QR code image",
}


def _preprocess_image(path_str: str) -> np.ndarray | None:
    try:
        with Image.open(path_str) as im:
            im = im.convert("RGB")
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
            arr = arr.transpose(2, 0, 1)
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

        self._account_key = ""
        self._cache_path: Path | None = None
        self._failed_cache_path: Path | None = None
        self._embeddings: dict[str, np.ndarray] = {}
        self._failed_keys: set[str] = set()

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

            self._text_sess = ort.InferenceSession(
                str(self.model_dir / "text_model_quantized.onnx"),
                providers=["CPUExecutionProvider"],
            )
            self._vision_sess = ort.InferenceSession(
                str(self.model_dir / "vision_model_quantized.onnx"),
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
                    self._failed_keys = set(json.loads(failed_path.read_text(encoding="utf-8")))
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
            self._failed_cache_path.write_text(
                json.dumps(sorted(self._failed_keys), ensure_ascii=False),
                encoding="utf-8",
            )

    def encode_texts(self, prompts: list[str]) -> np.ndarray:
        self._ensure_loaded()
        missing = list(dict.fromkeys(p for p in prompts if p not in self._text_cache))
        if missing:
            # Batch encode in chunks of 64 for high throughput across all 76 presets
            for i in range(0, len(missing), 64):
                chunk = missing[i : i + 64]
                encs = self._tokenizer.encode_batch(chunk)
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
                for p, v in zip(chunk, embeds):
                    self._text_cache[p] = v
        return np.stack([self._text_cache[p] for p in prompts], axis=0)

    def start_indexing(
        self, account_dir: str, items: list[dict[str, Any]], max_items: int = 0
    ) -> dict[str, Any]:
        self.bind_account(account_dir)
        with self.lock:
            if self._running:
                return self.status(items)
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
        """Vectorized count + total_bytes for all 76 built-in AI presets with single batched text encoding."""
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
                {"id": k, "parent": v.get("parent", ""), "label": v["label"], "count": 0, "total_bytes": 0}
                for k, v in PRESETS.items()
            ]

        # Pre-encode all unique prompts across all 76 presets in one batched pass
        all_prompts: list[str] = []
        for spec in PRESETS.values():
            all_prompts.extend(spec["positive"])
            all_prompts.extend(spec["negative"])
        unique_prompts = list(dict.fromkeys(all_prompts))
        prompt_mat = self.encode_texts(unique_prompts)  # [U, 512]
        p_idx = {p: i for i, p in enumerate(unique_prompts)}

        mat = np.stack(vecs_list, axis=0).astype(np.float32)  # [M, 512]
        sim_all = mat @ prompt_mat.T  # [M, U] — computed ONCE for all 76 presets!
        sizes_arr = np.array(sizes_list, dtype=np.int64)

        out: list[dict[str, Any]] = []
        for pid, spec in PRESETS.items():
            pos_cols = [p_idx[p] for p in spec["positive"]]
            neg_cols = [p_idx[p] for p in spec["negative"]]
            pos_best = np.max(sim_all[:, pos_cols], axis=1)
            neg_best = np.max(sim_all[:, neg_cols], axis=1)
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
        exclude_fav: bool = False,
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

        pos_vecs = self.encode_texts(pos_prompts)
        neg_vecs = self.encode_texts(neg_prompts)

        with self.lock:
            matched_items: list[dict[str, Any]] = []
            vecs_list: list[np.ndarray] = []
            for it in items:
                vec = self._embeddings.get(it.get("media_key", ""))
                if vec is not None:
                    matched_items.append(it)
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

        mat = np.stack(vecs_list, axis=0).astype(np.float32)
        pos_best = np.max(mat @ pos_vecs.T, axis=1)
        neg_best = np.max(mat @ neg_vecs.T, axis=1)
        diff = np.clip((pos_best - neg_best) * 45.0, -20.0, 20.0)
        probs = 1.0 / (1.0 + np.exp(-diff))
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
            if exclude_fav and it.get("media_key") in fav_set:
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

    def classify_favorite_keys(
        self, fav_keys: list[str], min_confidence: float = 0.55
    ) -> dict[str, str]:
        """Auto-assign each favorited media_key to its best matching semantic favorite folder."""
        folder_map = [
            ("beauty", "人像写真"),
            ("anime", "二次元壁纸"),
            ("game", "游戏截图"),
            ("meme", "表情包"),
            ("screenshot", "聊天截图"),
            ("life_people", "生活合照"),
            ("pet", "萌宠"),
            ("food", "美食"),
            ("scenery", "风景"),
            ("goods", "数码手办"),
        ]
        with self.lock:
            valid_keys = [k for k in fav_keys if k in self._embeddings]
            if not valid_keys or not self.is_model_ready():
                return {}
            mat = np.stack([self._embeddings[k] for k in valid_keys], axis=0).astype(np.float32)

        all_prompts: list[str] = []
        for pid, _fname in folder_map:
            all_prompts.extend(PRESETS[pid]["positive"])
            all_prompts.extend(PRESETS[pid]["negative"])
        unique_prompts = list(dict.fromkeys(all_prompts))
        prompt_mat = self.encode_texts(unique_prompts)
        p_idx = {p: i for i, p in enumerate(unique_prompts)}
        sim_all = mat @ prompt_mat.T

        scores = np.zeros((len(valid_keys), len(folder_map)), dtype=np.float32)
        for col, (pid, _fname) in enumerate(folder_map):
            spec = PRESETS[pid]
            pos_cols = [p_idx[p] for p in spec["positive"]]
            neg_cols = [p_idx[p] for p in spec["negative"]]
            pos_best = np.max(sim_all[:, pos_cols], axis=1)
            neg_best = np.max(sim_all[:, neg_cols], axis=1)
            diff = np.clip((pos_best - neg_best) * 45.0, -20.0, 20.0)
            probs = 1.0 / (1.0 + np.exp(-diff))
            probs = np.where(pos_best >= 0.20, probs, probs * 0.5)
            scores[:, col] = probs

        assignments: dict[str, str] = {}
        best_cols = np.argmax(scores, axis=1)
        best_vals = np.max(scores, axis=1)
        for k, col, val in zip(valid_keys, best_cols.tolist(), best_vals.tolist()):
            if float(val) >= min_confidence:
                assignments[k] = folder_map[col][1]
        return assignments

    def recommend(
        self,
        items: list[dict[str, Any]],
        fav_keys: set[str],
        dislike_keys: set[str],
        exclude_keys: set[str] | None = None,
        min_kb: float = 0.0,
        seed: int = 0,
        page: int = 1,
        page_size: int = 50,
        companion: LocalAIClusterEngine | None = None,
        rank_only: bool = False,
    ) -> dict[str, Any]:
        """Ins/Huaban-style personalized feed using CLIP Top-K favorite similarity minus dislike penalty."""
        excl = set(exclude_keys or set()) | set(dislike_keys)
        min_bytes = int(min_kb * 1024)

        # Share only vector references for this ranking, never merge the on-disk indexes.
        extra = {}
        if companion is not None:
            with companion.lock:
                extra = companion._embeddings.copy()
        with self.lock:
            vectors = extra | self._embeddings if extra else self._embeddings
            fav_vecs = [vectors[k] for k in fav_keys if k in vectors]
            dis_vecs = [vectors[k] for k in dislike_keys if k in vectors]
            cand_items: list[dict[str, Any]] = []
            cand_vecs: list[np.ndarray] = []
            seen_cand: set[str] = set()
            for it in items:
                mk = it.get("media_key", "")
                if not mk or mk in seen_cand or mk in excl:
                    continue
                if min_bytes > 0 and it.get("total_size", it.get("size", 0)) < min_bytes:
                    continue
                vec = vectors.get(mk)
                if vec is None:
                    continue
                seen_cand.add(mk)
                cand_items.append(it)
                cand_vecs.append(vec)

        if not cand_vecs:
            return {
                "seed_count": len(fav_vecs),
                "dislike_count": len(dis_vecs),
                "cold_start": len(fav_vecs) == 0,
                "total": 0,
                "page": page,
                "page_size": page_size,
                "items": [],
            }

        mat = np.stack(cand_vecs, axis=0).astype(np.float32)  # [M, 512]
        cold_start = len(fav_vecs) == 0

        if cold_start:
            # Cold-start aesthetic seed when user hasn't favorited any indexed photos yet
            seed_prompts = [
                "aesthetic high quality photography, visually pleasing composition",
                "beautiful portrait or scenic wallpaper art",
            ]
            pos_mat = self.encode_texts(seed_prompts)
            pos_sims = mat @ pos_mat.T
            like_score = np.max(pos_sims, axis=1)
        else:
            pos_mat = np.stack(fav_vecs, axis=0).astype(np.float32)  # [F, 512]
            pos_sims = mat @ pos_mat.T  # [M, F]
            k = min(3, pos_sims.shape[1])
            if k == 1:
                like_score = pos_sims[:, 0]
            else:
                # Top-K mean preserves multi-interest tastes (e.g. both cosplay and anime wallpapers)
                top_k = np.partition(pos_sims, -k, axis=1)[:, -k:]
                like_score = np.mean(top_k, axis=1)

        if dis_vecs:
            neg_mat = np.stack(dis_vecs, axis=0).astype(np.float32)
            neg_max = np.max(mat @ neg_mat.T, axis=1)
            raw_score = like_score - 0.55 * neg_max
        else:
            raw_score = like_score

        # When user clicks "换一批" (seed > 0), add controlled exploration jitter within high-taste pool
        rank_score = raw_score
        if seed > 0:
            rng = np.random.default_rng(seed)
            jitter = rng.normal(0.0, 0.045, size=len(raw_score)).astype(np.float32)
            rank_score = raw_score + jitter

        # Normalize display match percentage intuitively (0 ~ 99.5%)
        order = np.argsort(-rank_score)
        total = len(order)
        start = (page - 1) * page_size
        page_idx = order[start : start + page_size]

        top_val = float(np.max(raw_score)) if total > 0 else 1.0
        min_val = float(np.min(raw_score)) if total > 0 else 0.0
        span = max(0.08, top_val - min_val)

        page_items = []
        for idx in page_idx:
            it = cand_items[int(idx)]
            sc = float(raw_score[int(idx)])
            match_pct = max(45.0, min(99.5, 55.0 + ((sc - min_val) / span) * 44.0))
            score = round(match_pct, 1)
            page_items.append((it["id"], score) if rank_only else dict(it, rec_score=score))

        return {
            "seed_count": len(fav_vecs),
            "dislike_count": len(dis_vecs),
            "cold_start": cold_start,
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": page_items,
        }

    def find_similar_groups(
        self,
        items: list[dict[str, Any]],
        favorites: set[str] | None = None,
        threshold: float = 0.95,
        sort_by: str = "save_desc",
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        """Find visually similar image groups via blockwise CLIP cosine similarity + Union-Find.
        Automatically keeps the highest-quality copy (favorited > Ori > largest size > newest).
        """
        fav_set = favorites or set()
        with self.lock:
            cand_items: list[dict[str, Any]] = []
            vecs_list: list[np.ndarray] = []
            seen_ids: set[str] = set()
            for it in items:
                iid = it.get("id", "")
                mk = it.get("media_key", "")
                if not iid or iid in seen_ids:
                    continue
                vec = self._embeddings.get(mk)
                if vec is None:
                    continue
                seen_ids.add(iid)
                cand_items.append(it)
                vecs_list.append(vec)

        n = len(vecs_list)
        if n < 2:
            return {
                "threshold": threshold,
                "indexed_count": n,
                "group_count": 0,
                "redundant_count": 0,
                "redundant_bytes": 0,
                "redundant_ids": [],
                "page": page,
                "page_size": page_size,
                "groups": [],
            }

        mat = np.stack(vecs_list, axis=0).astype(np.float32)  # [N, 512]
        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        # Blockwise matrix multiplication to keep memory low and leverage BLAS speed
        block = 512
        for i in range(0, n, block):
            end_i = min(n, i + block)
            sims = mat[i:end_i] @ mat[i:].T  # [B, N - i]
            rows, cols = np.where(sims >= threshold)
            for r, c in zip(rows.tolist(), cols.tolist()):
                gi = i + r
                gj = i + c
                if gj > gi:
                    union(gi, gj)

        clusters: dict[int, list[int]] = {}
        for idx in range(n):
            root = find(idx)
            clusters.setdefault(root, []).append(idx)

        def hd_keep_key(it: dict[str, Any]) -> tuple[Any, ...]:
            is_fav = 1 if it.get("media_key") in fav_set else 0
            is_ori = 1 if it.get("quality") == "ori" else 0
            return (is_fav, is_ori, int(it.get("size", 0)), int(it.get("total_size", 0)), float(it.get("mtime", 0.0)))

        groups: list[dict[str, Any]] = []
        all_redundant_ids: list[str] = []
        total_redundant_bytes = 0

        for idxs in clusters.values():
            if len(idxs) < 2:
                continue
            # Cap extreme mega-clusters (e.g. blank images) to keep UI clean
            grp_items = [cand_items[k] for k in idxs]
            grp_items.sort(key=hd_keep_key, reverse=True)
            keep_it = grp_items[0]
            remove_its = grp_items[1:]
            # Compute average similarity of removed items to the kept HD master
            keep_vec = self._embeddings[keep_it["media_key"]].astype(np.float32)
            save_bytes = sum(int(x.get("total_size", x.get("size", 0))) for x in remove_its)
            total_redundant_bytes += save_bytes
            all_redundant_ids.extend(x["id"] for x in remove_its)

            members = []
            for rank, x in enumerate(grp_items[:16]):
                xv = self._embeddings[x["media_key"]].astype(np.float32)
                sim_pct = round(float(np.clip(np.dot(keep_vec, xv), 0.0, 1.0)) * 100.0, 1)
                members.append({
                    "id": x["id"],
                    "media_key": x["media_key"],
                    "filename": x["filename"],
                    "month": x.get("month", ""),
                    "quality": x.get("quality", "ori"),
                    "size": x.get("size", 0),
                    "total_size": x.get("total_size", 0),
                    "media_type": x.get("media_type", "image"),
                    "is_video_file": bool(x.get("is_video_file", False)),
                    "has_thumb": bool(x.get("thumb_path")),
                    "is_favorite": x.get("media_key") in fav_set,
                    "is_keep": rank == 0,
                    "sim_pct": sim_pct,
                })

            max_item_bytes = max(int(x.get("total_size", x.get("size", 0))) for x in grp_items)
            latest_mtime = max(float(x.get("mtime", 0.0)) for x in grp_items)
            max_sim_pct = max((m["sim_pct"] for m in members[1:]), default=100.0)

            groups.append({
                "group_id": f"sim_{keep_it['id']}",
                "count": len(grp_items),
                "save_bytes": save_bytes,
                "max_item_bytes": max_item_bytes,
                "latest_mtime": latest_mtime,
                "max_sim_pct": max_sim_pct,
                "keep_id": keep_it["id"],
                "remove_ids": [x["id"] for x in remove_its],
                "members": members,
            })

        if sort_by == "max_size_desc":
            groups.sort(key=lambda g: (g["max_item_bytes"], g["save_bytes"]), reverse=True)
        elif sort_by == "count_desc":
            groups.sort(key=lambda g: (g["count"], g["save_bytes"]), reverse=True)
        elif sort_by == "sim_desc":
            groups.sort(key=lambda g: (g["max_sim_pct"], g["save_bytes"]), reverse=True)
        elif sort_by == "time_desc":
            groups.sort(key=lambda g: (g["latest_mtime"], g["save_bytes"]), reverse=True)
        else:
            groups.sort(key=lambda g: (g["save_bytes"], g["count"]), reverse=True)
        start = (page - 1) * page_size
        return {
            "threshold": threshold,
            "indexed_count": n,
            "group_count": len(groups),
            "redundant_count": len(all_redundant_ids),
            "redundant_bytes": total_redundant_bytes,
            "redundant_ids": all_redundant_ids,
            "page": page,
            "page_size": page_size,
            "groups": groups[start : start + page_size],
        }

    def cluster_favorites_subgroups(
        self,
        items: list[dict[str, Any]],
        threshold: float = 0.86,
    ) -> dict[str, Any]:
        """Sub-cluster favorited items by visual/person similarity + auto fine-grained AI sub-label."""
        with self.lock:
            cand_items: list[dict[str, Any]] = []
            vecs_list: list[np.ndarray] = []
            seen_keys: set[str] = set()
            for it in items:
                mk = it.get("media_key", "")
                if not mk or mk in seen_keys:
                    continue
                vec = self._embeddings.get(mk)
                if vec is None:
                    continue
                seen_keys.add(mk)
                cand_items.append(it)
                vecs_list.append(vec)

        n = len(vecs_list)
        if n == 0:
            return {"indexed_count": 0, "cluster_count": 0, "clusters": []}

        mat = np.stack(vecs_list, axis=0).astype(np.float32)
        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        if n >= 2:
            sims = mat @ mat.T
            rows, cols = np.where(sims >= threshold)
            for r, c in zip(rows.tolist(), cols.tolist()):
                if c > r:
                    union(r, c)

        raw_groups: dict[int, list[int]] = {}
        for idx in range(n):
            raw_groups.setdefault(find(idx), []).append(idx)

        # Pick best fine-grained sub-branch label for each cluster centroid
        sub_presets = [(k, v) for k, v in PRESETS.items() if v.get("parent")]
        all_prompts: list[str] = []
        for _k, spec in sub_presets:
            all_prompts.extend(spec["positive"])
        unique_prompts = list(dict.fromkeys(all_prompts))
        p_mat = self.encode_texts(unique_prompts)
        p_idx = {p: i for i, p in enumerate(unique_prompts)}

        clusters: list[dict[str, Any]] = []
        ordered_groups = sorted(raw_groups.values(), key=len, reverse=True)
        for ci, idxs in enumerate(ordered_groups, start=1):
            if len(idxs) < 2 and len(ordered_groups) > 12:
                continue
            centroid = np.mean(mat[idxs], axis=0)
            centroid = centroid / (np.linalg.norm(centroid) + 1e-8)
            psim = centroid @ p_mat.T
            best_label = "相似人物 / 风格"
            best_score = -1.0
            for _pid, spec in sub_presets:
                sc = float(np.max([psim[p_idx[p]] for p in spec["positive"]]))
                if sc > best_score:
                    best_score = sc
                    best_label = spec["label"]

            grp_items = [cand_items[i] for i in idxs]
            total_bytes = sum(int(x.get("total_size", x.get("size", 0))) for x in grp_items)
            clusters.append({
                "cluster_id": f"fcl_{ci}",
                "suggested_name": f"{best_label} #{ci}",
                "ai_sub_label": best_label,
                "count": len(grp_items),
                "total_bytes": total_bytes,
                "item_ids": [x["id"] for x in grp_items],
                "preview_items": [
                    {
                        "id": x["id"],
                        "media_key": x["media_key"],
                        "filename": x["filename"],
                        "media_type": x.get("media_type", "image"),
                        "is_video_file": bool(x.get("is_video_file", False)),
                        "has_thumb": bool(x.get("thumb_path")),
                        "total_size": x.get("total_size", 0),
                    }
                    for x in grp_items[:6]
                ],
            })

        return {
            "indexed_count": n,
            "cluster_count": len(clusters),
            "clusters": clusters,
        }
