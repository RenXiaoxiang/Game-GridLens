"""多语言支持。

用法::

    from .i18n import t, set_language, LANGUAGES

    set_language("en")
    label.configure(text=t("btn.recognize"))   # -> "Recognize"

每加一种语言，只要在 :data:`STRINGS` 的每个 key 里补一条；缺条目会回退到
英文，再回退到中文，不会显示成 key 本身。
"""

from __future__ import annotations

LANGUAGES: dict[str, str] = {
    "zh": "中文",
    "en": "English",
    "ja": "日本語",
    "ru": "Русский",
    "fr": "Français",
    "de": "Deutsch",
    "it": "Italiano",
}

DEFAULT_LANGUAGE = "zh"
FALLBACKS = ("en", "zh")

_current = DEFAULT_LANGUAGE


def set_language(code: str) -> str:
    """切换语言，返回实际生效的代码（不认识的代码会忽略）。"""
    global _current
    if code in LANGUAGES:
        _current = code
    return _current


def get_language() -> str:
    return _current


def t(key: str, **kwargs) -> str:
    """取一条翻译，``kwargs`` 用 ``str.format`` 填占位符。"""
    entry = STRINGS.get(key)
    if entry is None:
        return key
    text = entry.get(_current)
    if text is None:
        for fallback in FALLBACKS:
            text = entry.get(fallback)
            if text is not None:
                break
    if text is None:
        return key
    try:
        return text.format(**kwargs) if kwargs else text
    except (KeyError, IndexError):
        return text


STRINGS: dict[str, dict[str, str]] = {
    # ------------------------------------------------------------ 窗口与标题
    "app.title": {
        "zh": "Game-GridLens · 观局",
        "en": "Game-GridLens",
        "ja": "Game-GridLens · 観局",
        "ru": "Game-GridLens",
        "fr": "Game-GridLens",
        "de": "Game-GridLens",
        "it": "Game-GridLens",
    },
    "label.screen": {
        "zh": "屏幕", "en": "Screen", "ja": "画面", "ru": "Экран",
        "fr": "Écran", "de": "Bildschirm", "it": "Schermo",
    },
    "label.game": {
        "zh": "棋种", "en": "Game", "ja": "ゲーム", "ru": "Игра",
        "fr": "Jeu", "de": "Spiel", "it": "Gioco",
    },
    "label.side": {
        "zh": "我方", "en": "Side", "ja": "手番", "ru": "Сторона",
        "fr": "Camp", "de": "Seite", "it": "Lato",
    },
    "label.boss": {
        "zh": "Boss", "en": "Boss", "ja": "ボス", "ru": "Босс",
        "fr": "Boss", "de": "Boss", "it": "Boss",
    },
    "label.language": {
        "zh": "语言", "en": "Language", "ja": "言語", "ru": "Язык",
        "fr": "Langue", "de": "Sprache", "it": "Lingua",
    },
    "btn.recognize": {
        "zh": "识别", "en": "Recognize", "ja": "認識", "ru": "Распознать",
        "fr": "Reconnaître", "de": "Erkennen", "it": "Riconosci",
    },
    "btn.calibrate": {
        "zh": "手动标定", "en": "Calibrate", "ja": "手動調整", "ru": "Калибровка",
        "fr": "Calibrer", "de": "Kalibrieren", "it": "Calibra",
    },
    "btn.save": {
        "zh": "保存截图", "en": "Save shot", "ja": "画像を保存", "ru": "Сохранить",
        "fr": "Capturer", "de": "Aufnehmen", "it": "Salva",
    },
    "btn.baseline": {
        "zh": "记录开局", "en": "Set start", "ja": "開始を記録", "ru": "Начало",
        "fr": "Début", "de": "Start", "it": "Inizio",
    },
    "btn.auto": {
        "zh": "自动跟随", "en": "Auto watch", "ja": "自動追従", "ru": "Авто",
        "fr": "Auto", "de": "Auto", "it": "Auto",
    },
    "panel.position": {
        "zh": "当前局面", "en": "Position", "ja": "現在の局面", "ru": "Позиция",
        "fr": "Position", "de": "Stellung", "it": "Posizione",
    },
    "panel.analysis": {
        "zh": "分析建议", "en": "Analysis", "ja": "分析", "ru": "Анализ",
        "fr": "Analyse", "de": "Analyse", "it": "Analisi",
    },
    "hint.start": {
        "zh": "选好屏幕和游戏，点「识别」\n棋盘会自动定位；卡牌类走区域识别",
        "en": "Pick a screen and game, then hit Recognize.\nBoards are located automatically.",
        "ja": "画面とゲームを選び、「認識」を押してください。\n盤面は自動で検出します。",
        "ru": "Выберите экран и игру, затем нажмите «Распознать».",
        "fr": "Choisissez un écran et un jeu, puis lancez la reconnaissance.",
        "de": "Bildschirm und Spiel wählen, dann „Erkennen“ drücken.",
        "it": "Scegli schermo e gioco, poi premi Riconosci.",
    },
    # ------------------------------------------------------------ 状态栏
    "status.ready": {
        "zh": "就绪", "en": "Ready", "ja": "準備完了", "ru": "Готово",
        "fr": "Prêt", "de": "Bereit", "it": "Pronto",
    },
    "status.running": {
        "zh": "识别中……", "en": "Recognizing…", "ja": "認識中…", "ru": "Распознавание…",
        "fr": "Reconnaissance…", "de": "Erkenne…", "it": "Riconoscimento…",
    },
    "status.no_board": {
        "zh": "没找到棋盘", "en": "No board found", "ja": "盤面が見つかりません",
        "ru": "Доска не найдена", "fr": "Plateau introuvable",
        "de": "Kein Brett gefunden", "it": "Nessun tavoliere",
    },
    "status.no_areas": {
        "zh": "缺少区域配置", "en": "Missing area config", "ja": "領域設定がありません",
        "ru": "Нет настроек областей", "fr": "Configuration manquante",
        "de": "Bereich fehlt", "it": "Configurazione mancante",
    },
    "status.calibrating": {
        "zh": "手动标定：在弹出的窗口里点四个角（Esc 取消）",
        "en": "Calibrate: click the four corners (Esc to cancel)",
        "ja": "手動調整：四隅をクリック（Escで中止）",
        "ru": "Калибровка: укажите четыре угла (Esc — отмена)",
        "fr": "Calibrage : cliquez les quatre coins (Échap pour annuler)",
        "de": "Kalibrieren: vier Ecken klicken (Esc bricht ab)",
        "it": "Calibra: clicca i quattro angoli (Esc per annullare)",
    },
    "status.cancelled": {
        "zh": "已取消标定", "en": "Calibration cancelled", "ja": "調整を中止しました",
        "ru": "Калибровка отменена", "fr": "Calibrage annulé",
        "de": "Kalibrierung abgebrochen", "it": "Calibrazione annullata",
    },
    # ------------------------------------------------------------ 游戏名
    "game.gomoku": {
        "zh": "五子棋", "en": "Gomoku", "ja": "五目並べ", "ru": "Гомоку",
        "fr": "Gomoku", "de": "Gomoku", "it": "Gomoku",
    },
    "game.go": {
        "zh": "围棋", "en": "Go", "ja": "囲碁", "ru": "Го",
        "fr": "Go", "de": "Go", "it": "Go",
    },
    "game.xiangqi": {
        "zh": "中国象棋", "en": "Xiangqi", "ja": "中国将棋", "ru": "Сянци",
        "fr": "Xiangqi", "de": "Xiangqi", "it": "Xiangqi",
    },
    "game.chess": {
        "zh": "国际象棋", "en": "Chess", "ja": "チェス", "ru": "Шахматы",
        "fr": "Échecs", "de": "Schach", "it": "Scacchi",
    },
    "game.mahjong_soul": {
        "zh": "雀魂麻将", "en": "Mahjong Soul", "ja": "雀魂", "ru": "Маджонг",
        "fr": "Mahjong Soul", "de": "Mahjong Soul", "it": "Mahjong Soul",
    },
    "game.balatro": {
        "zh": "小丑牌", "en": "Balatro", "ja": "バラトロ", "ru": "Balatro",
        "fr": "Balatro", "de": "Balatro", "it": "Balatro",
    },
    "game.hearthstone": {
        "zh": "炉石传说", "en": "Hearthstone", "ja": "ハースストーン", "ru": "Hearthstone",
        "fr": "Hearthstone", "de": "Hearthstone", "it": "Hearthstone",
    },
    # ------------------------------------------------------------ 我方
    "side.black": {
        "zh": "黑棋", "en": "Black", "ja": "黒", "ru": "Чёрные",
        "fr": "Noirs", "de": "Schwarz", "it": "Nero",
    },
    "side.white": {
        "zh": "白棋", "en": "White", "ja": "白", "ru": "Белые",
        "fr": "Blancs", "de": "Weiß", "it": "Bianco",
    },
    "side.red": {
        "zh": "红方", "en": "Red", "ja": "赤", "ru": "Красные",
        "fr": "Rouge", "de": "Rot", "it": "Rosso",
    },
    "side.black_side": {
        "zh": "黑方", "en": "Black", "ja": "黒", "ru": "Чёрные",
        "fr": "Noirs", "de": "Schwarz", "it": "Nero",
    },
    "side.white_side": {
        "zh": "白方", "en": "White", "ja": "白", "ru": "Белые",
        "fr": "Blancs", "de": "Weiß", "it": "Bianco",
    },
    "side.self": {
        "zh": "自家", "en": "Mine", "ja": "自分", "ru": "Свой",
        "fr": "Moi", "de": "Eigen", "it": "Mio",
    },
    "side.solo": {
        "zh": "单人", "en": "Solo", "ja": "ソロ", "ru": "Один",
        "fr": "Solo", "de": "Solo", "it": "Solo",
    },
    "side.none": {
        "zh": "无", "en": "None", "ja": "なし", "ru": "Нет",
        "fr": "Aucun", "de": "Keine", "it": "Nessuno",
    },
    # ------------------------------------------------------------ 日志
    "log.switched": {
        "zh": "已切到 {game}（{mode}）", "en": "Switched to {game} ({mode})",
        "ja": "{game} に切り替え（{mode}）", "ru": "Переключено на {game} ({mode})",
        "fr": "Jeu : {game} ({mode})", "de": "Gewechselt zu {game} ({mode})",
        "it": "Passato a {game} ({mode})",
    },
    "log.auto_on": {
        "zh": "自动跟随已开启：画面有变化并稳定后会自动识别",
        "en": "Auto watch on: recognizes once the screen changes and settles",
        "ja": "自動追従オン：画面が変化して落ち着いたら認識します",
        "ru": "Авто включено: распознавание после стабилизации экрана",
        "fr": "Suivi auto : reconnaissance dès que l'image se stabilise",
        "de": "Auto an: erkennt, sobald das Bild ruhig ist",
        "it": "Auto attivo: riconosce quando l'immagine si stabilizza",
    },
    "log.auto_off": {
        "zh": "自动跟随已关闭", "en": "Auto watch off", "ja": "自動追従オフ",
        "ru": "Авто выключено", "fr": "Suivi auto désactivé",
        "de": "Auto aus", "it": "Auto disattivato",
    },
    "log.baseline": {
        "zh": "已记录开局基准：小丑牌 {jokers} 张，手牌 {hand} 张",
        "en": "Start baseline saved: {jokers} jokers, {hand} cards",
        "ja": "開始基準を記録：ジョーカー{jokers}枚、手札{hand}枚",
        "ru": "Старт сохранён: джокеров {jokers}, карт {hand}",
        "fr": "Début enregistré : {jokers} jokers, {hand} cartes",
        "de": "Start gespeichert: {jokers} Joker, {hand} Karten",
        "it": "Inizio salvato: {jokers} jolly, {hand} carte",
    },
    # ------------------------------------------------------------ 分析通用
    "an.winrate": {
        "zh": "胜率估算：{a} / {b}", "en": "Win rate: {a} / {b}",
        "ja": "勝率推定：{a} / {b}", "ru": "Оценка победы: {a} / {b}",
        "fr": "Victoire estimée : {a} / {b}", "de": "Siegquote: {a} / {b}",
        "it": "Vittoria stimata: {a} / {b}",
    },
    "an.best": {
        "zh": "本手最高：{score} 分（{hand}）", "en": "Best this turn: {score} ({hand})",
        "ja": "今回最善：{score}点（{hand}）", "ru": "Лучший ход: {score} ({hand})",
        "fr": "Meilleur coup : {score} ({hand})", "de": "Bester Zug: {score} ({hand})",
        "it": "Mossa migliore: {score} ({hand})",
    },
    "an.current_hand": {
        "zh": "当前牌型：{hand}", "en": "Current hand: {hand}",
        "ja": "現在の役：{hand}", "ru": "Текущая комбинация: {hand}",
        "fr": "Main actuelle : {hand}", "de": "Aktuelle Hand: {hand}",
        "it": "Mano attuale: {hand}",
    },
    "an.phase": {
        "zh": "阶段：{name} —— {desc}", "en": "Stage: {name} — {desc}",
        "ja": "段階：{name} — {desc}", "ru": "Этап: {name} — {desc}",
        "fr": "Étape : {name} — {desc}", "de": "Phase: {name} — {desc}",
        "it": "Fase: {name} — {desc}",
    },
    "an.remaining": {
        "zh": "有效牌（场上剩余）：{tiles}", "en": "Useful tiles left: {tiles}",
        "ja": "有効牌（残り）：{tiles}", "ru": "Полезные тайлы: {tiles}",
        "fr": "Tuiles utiles : {tiles}", "de": "Nützliche Steine: {tiles}",
        "it": "Tessere utili: {tiles}",
    },
    "an.shanten": {
        "zh": "手牌 {n} 张，{state}（{type}）", "en": "{n} tiles, {state} ({type})",
        "ja": "手牌{n}枚、{state}（{type}）", "ru": "{n} тайлов, {state} ({type})",
        "fr": "{n} tuiles, {state} ({type})", "de": "{n} Steine, {state} ({type})",
        "it": "{n} tessere, {state} ({type})",
    },
    "state.agari": {
        "zh": "已和牌", "en": "won", "ja": "和了", "ru": "выигрыш",
        "fr": "gagnée", "de": "gewonnen", "it": "vinta",
    },
    "state.tenpai": {
        "zh": "听牌", "en": "ready", "ja": "聴牌", "ru": "тенпай",
        "fr": "prête", "de": "bereit", "it": "pronta",
    },
    "state.n_shanten": {
        "zh": "{n} 向听", "en": "{n} shanten", "ja": "{n}シャンテン",
        "ru": "{n} шантен", "fr": "{n} shanten", "de": "{n} Shanten",
        "it": "{n} shanten",
    },
    "an.territory": {
        "zh": "目数：黑 {black} / 白 {white}（贴目 {komi}）",
        "en": "Score: Black {black} / White {white} (komi {komi})",
        "ja": "地合い：黒 {black} / 白 {white}（コミ {komi}）",
        "ru": "Очки: чёрные {black} / белые {white} (коми {komi})",
        "fr": "Score : Noirs {black} / Blancs {white} (komi {komi})",
        "de": "Punkte: Schwarz {black} / Weiß {white} (Komi {komi})",
        "it": "Punti: Nero {black} / Bianco {white} (komi {komi})",
    },
    "an.no_suggestion": {
        "zh": "当前没有可用的建议。", "en": "No suggestion available.",
        "ja": "提案はありません。", "ru": "Нет рекомендаций.",
        "fr": "Aucune suggestion.", "de": "Kein Vorschlag.", "it": "Nessun consiglio.",
    },
}
