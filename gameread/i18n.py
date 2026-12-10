"""多语言支持。

用法::

    from .i18n import t, set_language, LANGUAGES

    set_language("en")
    label.configure(text=t("btn.recognize"))   # -> "Recognize"

每加一种语言，只要在 :data:`STRINGS` 的每个 key 里补一条；缺条目会回退到
英文，再回退到中文，不会显示成 key 本身。

Multi-language support.

To add a language, add one entry to every key in :data:`STRINGS`; a missing entry
falls back to English, then to Chinese, and never shows the raw key.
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
    """切换语言，返回实际生效的代码（不认识的代码会忽略）。

    Switch language and return the code that took effect (unknown codes are ignored).
    """
    global _current
    if code in LANGUAGES:
        _current = code
    return _current


def get_language() -> str:
    """当前生效的语言代码（如 ``zh``）。

    Currently active language code (e.g. ``zh``).
    """
    return _current


def t(key: str, **kwargs) -> str:
    """取一条翻译，``kwargs`` 用 ``str.format`` 填占位符。

    Look up one translation; ``kwargs`` fill the ``str.format`` placeholders.
    """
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
    # ------------------------------------------------------------ 窗口与标题 / window and title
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
    # ------------------------------------------------------------ 状态栏 / status bar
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
    # ------------------------------------------------------------ 游戏名 / game names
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
    # ------------------------------------------------------------ 我方 / my side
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
    # ------------------------------------------------------------ 日志 / logs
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
    # ------------------------------------------------------------ 分析通用 / analysis, shared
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
    # ------------------------------------------------------------ 分析细节 / analysis details
    "an.failed": {
        "zh": "分析失败：{err}", "en": "Analysis failed: {err}",
        "ja": "分析に失敗：{err}", "ru": "Ошибка анализа: {err}",
        "fr": "Échec de l'analyse : {err}", "de": "Analyse fehlgeschlagen: {err}",
        "it": "Analisi fallita: {err}",
    },
    "an.fastest_win": {
        "zh": "最快 {n} 手赢：{reason}", "en": "Win in {n} moves: {reason}",
        "ja": "最短{n}手で勝ち：{reason}", "ru": "Победа за {n} ходов: {reason}",
        "fr": "Gain en {n} coups : {reason}", "de": "Sieg in {n} Zügen: {reason}",
        "it": "Vittoria in {n} mosse: {reason}",
    },
    "an.kill": {
        "zh": "杀棋：{reason}", "en": "Kill: {reason}",
        "ja": "詰み：{reason}", "ru": "Мат: {reason}",
        "fr": "Mat : {reason}", "de": "Matt: {reason}", "it": "Matto: {reason}",
    },
    "an.territory_line": {
        "zh": "目数：黑 {black} / 白 {white}（贴目 {komi}）",
        "en": "Score: Black {black} / White {white} (komi {komi})",
        "ja": "地合い：黒 {black} / 白 {white}（コミ {komi}）",
        "ru": "Очки: чёрные {black} / белые {white} (коми {komi})",
        "fr": "Score : Noirs {black} / Blancs {white} (komi {komi})",
        "de": "Punkte: Schwarz {black} / Weiß {white} (Komi {komi})",
        "it": "Punti: Nero {black} / Bianco {white} (komi {komi})",
    },
    "an.material": {
        "zh": "子力差 {diff:+.1f}，胜率估算：{a} / {b}",
        "en": "Material {diff:+.1f}, win rate: {a} / {b}",
        "ja": "駒得 {diff:+.1f}、勝率推定：{a} / {b}",
        "ru": "Материал {diff:+.1f}, оценка победы: {a} / {b}",
        "fr": "Matériel {diff:+.1f}, victoire estimée : {a} / {b}",
        "de": "Material {diff:+.1f}, Siegquote: {a} / {b}",
        "it": "Materiale {diff:+.1f}, vittoria stimata: {a} / {b}",
    },
    "an.next_move": {
        "zh": "{name} 的常见下一手（第 {step} 手）",
        "en": "Typical next move in {name} (move {step})",
        "ja": "{name}の定番の次の一手（{step}手目）",
        "ru": "Типичный следующий ход в {name} (ход {step})",
        "fr": "Coup suivant usuel ({name}, coup {step})",
        "de": "Üblicher nächster Zug ({name}, Zug {step})",
        "it": "Mossa tipica ({name}, mossa {step})",
    },
    "an.river": {
        "zh": "牌河：{parts}", "en": "Discards: {parts}",
        "ja": "捨て牌：{parts}", "ru": "Сброс: {parts}",
        "fr": "Défausses : {parts}", "de": "Ablage: {parts}", "it": "Scarti: {parts}",
    },
    "an.river_item": {
        "zh": "{who} {n} 张", "en": "{who} {n}", "ja": "{who} {n}枚",
        "ru": "{who}: {n}", "fr": "{who} : {n}", "de": "{who}: {n}", "it": "{who}: {n}",
    },
    "an.yaku": {
        "zh": "目标牌型：{yaku}", "en": "Target hand: {yaku}",
        "ja": "狙う役：{yaku}", "ru": "Целевая комбинация: {yaku}",
        "fr": "Main visée : {yaku}", "de": "Zielhand: {yaku}", "it": "Mano obiettivo: {yaku}",
    },
    "an.seen_discards": {
        "zh": "场上已见 {n} 张废牌，剩余牌按公开信息计算",
        "en": "{n} discards visible; remaining counted from public info only",
        "ja": "捨て牌{n}枚。残りは公開情報のみで計算",
        "ru": "Видно {n} сбросов; остаток считается по открытым данным",
        "fr": "{n} défausses visibles ; reste calculé sur les infos publiques",
        "de": "{n} Ablagen sichtbar; Rest aus öffentlichen Infos",
        "it": "{n} scarti visibili; resto calcolato su info pubbliche",
    },
    "bal.blind": {
        "zh": "盲选期望：出 {n} 张约 {ev} 分", "en": "Blind play: {n} cards ≈ {ev} pts",
        "ja": "ブラインド期待値：{n}枚で約{ev}点", "ru": "Вслепую: {n} карт ≈ {ev}",
        "fr": "À l'aveugle : {n} cartes ≈ {ev}", "de": "Blind: {n} Karten ≈ {ev} Pkt.",
        "it": "Alla cieca: {n} carte ≈ {ev}",
    },
    "bal.blind_odds": {
        "zh": "牌型概率：{list}", "en": "Hand odds: {list}",
        "ja": "役の確率：{list}", "ru": "Вероятности комбинаций: {list}",
        "fr": "Probabilités des mains : {list}", "de": "Handchancen: {list}",
        "it": "Probabilità mani: {list}",
    },
    "bal.debuffed": {
        "zh": "被削弱（不计分）：{cards}", "en": "Debuffed (score nothing): {cards}",
        "ja": "デバフ（得点なし）：{cards}", "ru": "Ослаблены (не считаются): {cards}",
        "fr": "Affaiblies (ne comptent pas) : {cards}", "de": "Entwertet (zählen nicht): {cards}",
        "it": "Indebolite (non contano): {cards}",
    },
    "bal.keep": {
        "zh": "留牌：保留 {cards} —— {reason}", "en": "Keep {cards} — {reason}",
        "ja": "残す：{cards} — {reason}", "ru": "Оставить {cards} — {reason}",
        "fr": "Garder {cards} — {reason}", "de": "Behalten: {cards} — {reason}",
        "it": "Tieni {cards} — {reason}",
    },
    "bal.keep_hint": {
        "zh": "留牌：{reason}", "en": "Hold: {reason}",
        "ja": "キープ：{reason}", "ru": "Держать: {reason}",
        "fr": "Conserver : {reason}", "de": "Halten: {reason}", "it": "Conserva: {reason}",
    },
    "bal.enhance": {
        "zh": "增强牌：{list}", "en": "Enhancements: {list}",
        "ja": "強化カード：{list}", "ru": "Усиления: {list}",
        "fr": "Améliorations : {list}", "de": "Verbesserungen: {list}",
        "it": "Potenziamenti: {list}",
    },
    "bal.enhance_bonus": {
        "zh": "增强加成：+{chips} 筹码、+{mult:g} 倍率、×{x:g}",
        "en": "Enhancement bonus: +{chips} chips, +{mult:g} mult, ×{x:g}",
        "ja": "強化ボーナス：+{chips}チップ、+{mult:g}倍、×{x:g}",
        "ru": "Бонус усилений: +{chips} фишек, +{mult:g} множителя, ×{x:g}",
        "fr": "Bonus d'amélioration : +{chips} jetons, +{mult:g} mult, ×{x:g}",
        "de": "Verbesserungsbonus: +{chips} Chips, +{mult:g} Mult, ×{x:g}",
        "it": "Bonus potenziamento: +{chips} gettoni, +{mult:g} mult, ×{x:g}",
    },
    "bal.joker_target": {
        "zh": "该找的小丑：{list}", "en": "Jokers to look for: {list}",
        "ja": "狙うジョーカー：{list}", "ru": "Искать джокеров: {list}",
        "fr": "Jokers à viser : {list}", "de": "Gesuchte Joker: {list}",
        "it": "Jolly da cercare: {list}",
    },
    "bal.baseline": {
        "zh": "对比开局（{time}）：小丑牌 {before} → {after}（{delta}）",
        "en": "Vs start ({time}): {before} → {after} jokers ({delta})",
        "ja": "開始比（{time}）：ジョーカー{before}→{after}（{delta}）",
        "ru": "С начала ({time}): джокеров {before} → {after} ({delta})",
        "fr": "Depuis le début ({time}) : {before} → {after} jokers ({delta})",
        "de": "Seit Start ({time}): {before} → {after} Joker ({delta})",
        "it": "Dall'inizio ({time}): {before} → {after} jolly ({delta})",
    },
    "bal.next_odds": {
        "zh": "下一手概率（牌池 {pool} 张）：{list}",
        "en": "Next hand odds (pool {pool}): {list}",
        "ja": "次の手の確率（山{pool}枚）：{list}",
        "ru": "Шансы следующей руки (колода {pool}): {list}",
        "fr": "Probabilités main suivante (pioche {pool}) : {list}",
        "de": "Chancen nächste Hand (Stapel {pool}): {list}",
        "it": "Probabilità mano successiva (mazzo {pool}): {list}",
    },
    # ------------------------------------------------------------ 局面区 / position panel
    "ui.hand_count": {
        "zh": "手牌 {n} 张", "en": "{n} cards in hand", "ja": "手札 {n} 枚",
        "ru": "Карт в руке: {n}", "fr": "{n} cartes en main", "de": "{n} Karten auf der Hand",
        "it": "{n} carte in mano",
    },
    "ui.fusion_frames": {
        "zh": "多帧融合：{n} 帧投票",
        "en": "Multi-frame fusion: {n} frames voted",
        "ja": "マルチフレーム融合：{n} フレーム投票",
        "ru": "Слияние кадров: голосов {n}",
        "fr": "Fusion multi-images : {n} images votées",
        "de": "Mehrbild-Fusion: {n} Bilder abgestimmt",
        "it": "Fusione multi-frame: {n} frame votati",
    },
    "ui.fusion_ok": {
        "zh": "融合后各格一致，没有争议点",
        "en": "All cells agreed after fusion",
        "ja": "融合後、全マス一致",
        "ru": "После слияния все клетки совпали",
        "fr": "Toutes les cases concordent après fusion",
        "de": "Nach der Fusion stimmen alle Felder überein",
        "it": "Dopo la fusione tutte le caselle concordano",
    },
    "ui.fusion_unsure": {
        "zh": "⚠ {n} 格多帧投票不一致，建议复核",
        "en": "⚠ {n} cells disagreed across frames",
        "ja": "⚠ {n} マスでフレーム間の不一致",
        "ru": "⚠ {n} клеток расходятся между кадрами",
        "fr": "⚠ {n} cases divergent entre les images",
        "de": "⚠ {n} Felder weichen zwischen Bildern ab",
        "it": "⚠ {n} caselle discordanti tra i frame",
    },
    "ui.joker_count": {
        "zh": "小丑牌 {n} 张", "en": "{n} jokers", "ja": "ジョーカー {n} 枚",
        "ru": "Джокеров: {n}", "fr": "{n} jokers", "de": "{n} Joker", "it": "{n} jolly",
    },
    "ui.no_hand_template": {
        "zh": "⚠ 有手牌没匹配上模板", "en": "⚠ Some cards did not match a template",
        "ja": "⚠ テンプレートに一致しない手札があります",
        "ru": "⚠ Часть карт не совпала с шаблоном",
        "fr": "⚠ Certaines cartes ne correspondent pas",
        "de": "⚠ Einige Karten passen zu keinem Template",
        "it": "⚠ Alcune carte non corrispondono",
    },
    "ui.no_joker_template": {
        "zh": "⚠ 有小丑牌没认出来，模板放 templates/balatro/jokers/",
        "en": "⚠ Unknown jokers — put templates in templates/balatro/jokers/",
        "ja": "⚠ 未認識のジョーカー。templates/balatro/jokers/ に追加してください",
        "ru": "⚠ Неизвестные джокеры — шаблоны в templates/balatro/jokers/",
        "fr": "⚠ Jokers inconnus — modèles dans templates/balatro/jokers/",
        "de": "⚠ Unbekannte Joker — Vorlagen nach templates/balatro/jokers/",
        "it": "⚠ Jolly sconosciuti — modelli in templates/balatro/jokers/",
    },
    "ui.incomplete": {
        "zh": "识别不完整，先修正上面的问题再看建议。",
        "en": "Recognition incomplete — fix the issues above first.",
        "ja": "認識が不完全です。上の問題を先に解決してください。",
        "ru": "Распознавание неполное — сначала исправьте проблемы выше.",
        "fr": "Reconnaissance incomplète — corrigez d'abord les points ci-dessus.",
        "de": "Erkennung unvollständig — erst die Punkte oben beheben.",
        "it": "Riconoscimento incompleto — prima correggi i problemi sopra.",
    },
    # ------------------------------------------------------------ 麻将牌型名 / mahjong hand names
    "type.standard": {
        "zh": "标准型", "en": "standard", "ja": "標準形", "ru": "стандартная",
        "fr": "standard", "de": "Standard", "it": "standard",
    },
    "type.chiitoi": {
        "zh": "七对子", "en": "seven pairs", "ja": "七対子", "ru": "семь пар",
        "fr": "sept paires", "de": "sieben Paare", "it": "sette coppie",
    },
    "type.kokushi": {
        "zh": "国士无双", "en": "thirteen orphans", "ja": "国士無双",
        "ru": "тринадцать сирот", "fr": "treize orphelins",
        "de": "dreizehn Waisen", "it": "tredici orfani",
    },
    # ------------------------------------------------------------ 设置对话框 / settings dialog
    "btn.settings": {
        "zh": "设置", "en": "Settings", "ja": "設定", "ru": "Настройки",
        "fr": "Réglages", "de": "Einstellungen", "it": "Impostazioni",
    },
    "settings.title": {
        "zh": "大模型设置", "en": "LLM Settings", "ja": "LLM 設定",
        "ru": "Настройки LLM", "fr": "Réglages LLM",
        "de": "LLM-Einstellungen", "it": "Impostazioni LLM",
    },
    "settings.preset": {
        "zh": "服务商", "en": "Provider", "ja": "プロバイダ", "ru": "Провайдер",
        "fr": "Fournisseur", "de": "Anbieter", "it": "Fornitore",
    },
    "settings.url": {
        "zh": "接口地址", "en": "Base URL", "ja": "エンドポイント", "ru": "Адрес API",
        "fr": "URL de base", "de": "Basis-URL", "it": "URL base",
    },
    "settings.model": {
        "zh": "模型名", "en": "Model", "ja": "モデル名", "ru": "Модель",
        "fr": "Modèle", "de": "Modell", "it": "Modello",
    },
    "settings.key": {
        "zh": "API Key", "en": "API Key", "ja": "APIキー", "ru": "API-ключ",
        "fr": "Clé API", "de": "API-Schlüssel", "it": "Chiave API",
    },
    "settings.enable": {
        "zh": "启用大模型解说", "en": "Enable LLM commentary", "ja": "LLM解説を有効化",
        "ru": "Включить пояснения LLM", "fr": "Activer les commentaires LLM",
        "de": "LLM-Kommentar aktivieren", "it": "Attiva commenti LLM",
    },
    "settings.test": {
        "zh": "测试连接", "en": "Test", "ja": "接続テスト", "ru": "Проверить",
        "fr": "Tester", "de": "Testen", "it": "Prova",
    },
    "settings.save": {
        "zh": "保存", "en": "Save", "ja": "保存", "ru": "Сохранить",
        "fr": "Enregistrer", "de": "Speichern", "it": "Salva",
    },
    "settings.cancel": {
        "zh": "取消", "en": "Cancel", "ja": "キャンセル", "ru": "Отмена",
        "fr": "Annuler", "de": "Abbrechen", "it": "Annulla",
    },
    "settings.testing": {
        "zh": "正在测试……", "en": "Testing…", "ja": "テスト中…", "ru": "Проверка…",
        "fr": "Test en cours…", "de": "Teste…", "it": "Verifica…",
    },
    "settings.ok": {
        "zh": "连接成功", "en": "Connected", "ja": "接続成功", "ru": "Успешно",
        "fr": "Connexion réussie", "de": "Verbunden", "it": "Connesso",
    },
    "settings.fail": {
        "zh": "连接失败：{err}", "en": "Failed: {err}", "ja": "失敗：{err}",
        "ru": "Ошибка: {err}", "fr": "Échec : {err}", "de": "Fehlgeschlagen: {err}",
        "it": "Fallito: {err}",
    },
    "settings.saved": {
        "zh": "已保存到 configs/llm.json", "en": "Saved to configs/llm.json",
        "ja": "configs/llm.json に保存しました", "ru": "Сохранено в configs/llm.json",
        "fr": "Enregistré dans configs/llm.json",
        "de": "Gespeichert in configs/llm.json", "it": "Salvato in configs/llm.json",
    },
    "mahjong.win": {
        "zh": "和牌：{yaku} —— {han} 番 {fu} 符，约 {points} 点",
        "en": "Win: {yaku} — {han} han {fu} fu, ~{points} pts",
        "ja": "和了：{yaku} — {han}翻{fu}符、約{points}点",
        "ru": "Выигрыш: {yaku} — {han} хан, {fu} фу, ~{points} очков",
        "fr": "Main gagnante : {yaku} — {han} han {fu} fu, ~{points} pts",
        "de": "Gewonnen: {yaku} — {han} Han {fu} Fu, ~{points} Pkt.",
        "it": "Vittoria: {yaku} — {han} han {fu} fu, ~{points} punti",
    },
    "mahjong.mjai": {
        "zh": "牌局可导出为 mjai（可喂给 Mortal 等 AI）",
        "en": "Game can be exported as mjai (feeds Mortal and similar AIs)",
        "ja": "mjai 形式で出力可能（Mortal などに渡せます）",
        "ru": "Партию можно выгрузить в mjai (для Mortal и подобных)",
        "fr": "Partie exportable en mjai (pour Mortal et autres)",
        "de": "Partie als mjai exportierbar (für Mortal u. Ä.)",
        "it": "Partita esportabile in mjai (per Mortal e simili)",
    },
    "settings.engines": {
        "zh": "引擎（可选）", "en": "Engines (optional)", "ja": "エンジン（任意）",
        "ru": "Движки (необязательно)", "fr": "Moteurs (optionnel)",
        "de": "Engines (optional)", "it": "Motori (opzionale)",
    },
    "settings.katago": {
        "zh": "KataGo 路径", "en": "KataGo path", "ja": "KataGo のパス",
        "ru": "Путь KataGo", "fr": "Chemin KataGo", "de": "KataGo-Pfad", "it": "Percorso KataGo",
    },
    "settings.katago_model": {
        "zh": "KataGo 模型", "en": "KataGo model", "ja": "KataGo モデル",
        "ru": "Модель KataGo", "fr": "Modèle KataGo", "de": "KataGo-Modell",
        "it": "Modello KataGo",
    },
    "settings.katago_remote": {
        "zh": "KataGo 远程地址", "en": "KataGo remote", "ja": "KataGo リモート",
        "ru": "Удалённый KataGo", "fr": "KataGo distant", "de": "KataGo remote",
        "it": "KataGo remoto",
    },
    "settings.docker_install": {
        "zh": "一键安装 Docker 版", "en": "Install via Docker", "ja": "Docker で導入",
        "ru": "Установить через Docker", "fr": "Installer via Docker",
        "de": "Per Docker installieren", "it": "Installa via Docker",
    },
    "settings.docker_need": {
        "zh": "需要先安装 Docker Desktop", "en": "Docker Desktop required",
        "ja": "Docker Desktop が必要です", "ru": "Требуется Docker Desktop",
        "fr": "Docker Desktop requis", "de": "Docker Desktop erforderlich",
        "it": "Richiede Docker Desktop",
    },
    "settings.docker_building": {
        "zh": "正在构建镜像（首次约 3~5 分钟，要下载 93MB 权重）……",
        "en": "Building image (3–5 min first time, downloads 93MB weights)…",
        "ja": "イメージをビルド中（初回3〜5分、93MBの重みをDL）…",
        "ru": "Сборка образа (3–5 мин, загрузка 93 МБ)…",
        "fr": "Construction de l'image (3–5 min, 93 Mo à télécharger)…",
        "de": "Image wird gebaut (3–5 Min., 93 MB Download)…",
        "it": "Costruzione immagine (3–5 min, 93MB da scaricare)…",
    },
    "settings.docker_running": {
        "zh": "容器已启动，远程地址已填好：127.0.0.1:12345",
        "en": "Container running; remote set to 127.0.0.1:12345",
        "ja": "コンテナ起動済み。リモートを 127.0.0.1:12345 に設定",
        "ru": "Контейнер запущен, адрес 127.0.0.1:12345",
        "fr": "Conteneur démarré, adresse 127.0.0.1:12345",
        "de": "Container läuft, Adresse 127.0.0.1:12345",
        "it": "Container avviato, indirizzo 127.0.0.1:12345",
    },
    "settings.docker_fail": {
        "zh": "安装失败：{err}", "en": "Install failed: {err}", "ja": "失敗：{err}",
        "ru": "Ошибка установки: {err}", "fr": "Échec : {err}",
        "de": "Fehlgeschlagen: {err}", "it": "Installazione fallita: {err}",
    },
    "settings.download_model": {
        "zh": "下载模型", "en": "Download model", "ja": "モデルをダウンロード",
        "ru": "Скачать модель", "fr": "Télécharger le modèle",
        "de": "Modell herunterladen", "it": "Scarica modello",
    },
    "settings.model_ready": {
        "zh": "模型已存在：{name}", "en": "Model present: {name}",
        "ja": "モデルあり：{name}", "ru": "Модель есть: {name}",
        "fr": "Modèle présent : {name}", "de": "Modell vorhanden: {name}",
        "it": "Modello presente: {name}",
    },
    "settings.model_downloading": {
        "zh": "正在下载模型：{percent}%", "en": "Downloading model: {percent}%",
        "ja": "モデルをダウンロード中：{percent}%", "ru": "Загрузка модели: {percent}%",
        "fr": "Téléchargement : {percent}%", "de": "Modell wird geladen: {percent}%",
        "it": "Download modello: {percent}%",
    },
    "settings.model_done": {
        "zh": "模型下载完成（{size} MB）", "en": "Model ready ({size} MB)",
        "ja": "モデルの準備完了（{size} MB）", "ru": "Модель готова ({size} МБ)",
        "fr": "Modèle prêt ({size} Mo)", "de": "Modell bereit ({size} MB)",
        "it": "Modello pronto ({size} MB)",
    },
    "settings.model_fail": {
        "zh": "模型下载失败：{err}", "en": "Download failed: {err}",
        "ja": "ダウンロード失敗：{err}", "ru": "Ошибка загрузки: {err}",
        "fr": "Échec du téléchargement : {err}", "de": "Download fehlgeschlagen: {err}",
        "it": "Download fallito: {err}",
    },
    "settings.mortal": {
        "zh": "Mortal 命令", "en": "Mortal command", "ja": "Mortal コマンド",
        "ru": "Команда Mortal", "fr": "Commande Mortal", "de": "Mortal-Befehl",
        "it": "Comando Mortal",
    },
    "settings.hint_engine": {
        "zh": "留空则不启用。KataGo 填 exe 路径，Mortal 填启动命令（如 python -m mortal）",
        "en": "Leave empty to disable. KataGo: exe path; Mortal: launch command",
        "ja": "空欄なら無効。KataGo は exe パス、Mortal は起動コマンド",
        "ru": "Пусто — выключено. KataGo: путь к exe; Mortal: команда запуска",
        "fr": "Vide = désactivé. KataGo : chemin exe ; Mortal : commande",
        "de": "Leer = aus. KataGo: exe-Pfad; Mortal: Startbefehl",
        "it": "Vuoto = disattivato. KataGo: percorso exe; Mortal: comando",
    },
    "btn.fusion": {
        "zh": "多帧融合", "en": "Multi-frame", "ja": "複数フレーム", "ru": "Мультикадр",
        "fr": "Multi-images", "de": "Mehrbild", "it": "Multi-frame",
    },
    "log.fusion_on": {
        "zh": "多帧融合已开启（识别变慢约 3 倍，结果更稳）",
        "en": "Multi-frame on (about 3x slower, steadier result)",
        "ja": "複数フレーム有効（約3倍遅いが安定）",
        "ru": "Мультикадр включён (в ~3 раза медленнее, но надёжнее)",
        "fr": "Multi-images activé (~3x plus lent, plus stable)",
        "de": "Mehrbild an (~3x langsamer, stabiler)",
        "it": "Multi-frame attivo (~3x più lento, più stabile)",
    },
    "log.fusion_off": {
        "zh": "多帧融合已关闭", "en": "Multi-frame off", "ja": "複数フレーム無効",
        "ru": "Мультикадр выключен", "fr": "Multi-images désactivé",
        "de": "Mehrbild aus", "it": "Multi-frame disattivato",
    },
    "msg.title.hint": {
        "zh": '提示', "en": 'Notice', "ja": 'お知らせ',
        "ru": 'Уведомление', "fr": 'Information', "de": 'Hinweis',
        "it": 'Avviso',
    },
    "msg.title.recognize": {
        "zh": '识别失败', "en": 'Recognition failed', "ja": '認識に失敗',
        "ru": 'Ошибка распознавания', "fr": 'Échec de la reconnaissance', "de": 'Erkennung fehlgeschlagen',
        "it": 'Riconoscimento fallito',
    },
    "msg.title.calibrate": {
        "zh": '标定失败', "en": 'Calibration failed', "ja": 'キャリブレーション失敗',
        "ru": 'Ошибка калибровки', "fr": 'Échec de la calibration', "de": 'Kalibrierung fehlgeschlagen',
        "it": 'Calibrazione fallita',
    },
    "msg.title.save": {
        "zh": '保存失败', "en": 'Save failed', "ja": '保存に失敗',
        "ru": 'Ошибка сохранения', "fr": "Échec de l'enregistrement", "de": 'Speichern fehlgeschlagen',
        "it": 'Salvataggio fallito',
    },
    "msg.title.cannot_save": {
        "zh": '不能保存', "en": 'Cannot save', "ja": '保存できません',
        "ru": 'Сохранение невозможно', "fr": 'Enregistrement impossible', "de": 'Speichern nicht möglich',
        "it": 'Salvataggio impossibile',
    },
    "msg.title.auto_follow": {
        "zh": '自动跟随', "en": 'Auto follow', "ja": '自動追従',
        "ru": 'Автослежение', "fr": 'Suivi automatique', "de": 'Automatisches Folgen',
        "it": 'Segui automatico',
    },
    "msg.no_screen": {
        "zh": '请先选择一个屏幕', "en": 'Please select a screen first', "ja": '先に画面を選択してください',
        "ru": 'Сначала выберите экран', "fr": "Choisissez d'abord un écran", "de": 'Bitte zuerst einen Bildschirm wählen',
        "it": 'Scegli prima uno schermo',
    },
    "msg.auto_follow_failed": {
        "zh": '初始化失败：{err}', "en": 'Initialization failed: {err}', "ja": '初期化に失敗：{err}',
        "ru": 'Ошибка инициализации: {err}', "fr": "Échec de l'initialisation : {err}", "de": 'Initialisierung fehlgeschlagen: {err}',
        "it": 'Inizializzazione fallita: {err}',
    },
    "msg.base_url_empty": {
        "zh": 'base_url 为空', "en": 'base_url is empty', "ja": 'base_url が空です',
        "ru": 'base_url пуст', "fr": 'base_url est vide', "de": 'base_url ist leer',
        "it": 'base_url è vuoto',
    },
    "msg.settings_save_failed": {
        "zh": '写入配置失败：{err}\n\n设置没有保存。请检查程序目录下 configs/ 的写权限，或把程序移到有写权限的目录。', "en": 'Failed to write the config: {err}\n\nSettings were not saved. Check write permission on configs/ next to the program, or move the program somewhere writable.', "ja": '設定の書き込みに失敗：{err}\n\n設定は保存されていません。プログラム横の configs/ の書き込み権限を確認するか、書き込み可能な場所へ移動してください。',
        "ru": 'Не удалось записать конфигурацию: {err}\n\nНастройки не сохранены. Проверьте права на запись в configs/ рядом с программой или перенесите программу.', "fr": "Échec de l'écriture de la configuration : {err}\n\nLes réglages n'ont pas été enregistrés. Vérifiez les droits d'écriture sur configs/ à côté du programme, ou déplacez-le.", "de": 'Konfiguration konnte nicht geschrieben werden: {err}\n\nEinstellungen wurden nicht gespeichert. Schreibrechte auf configs/ neben dem Programm prüfen oder das Programm verschieben.',
        "it": 'Scrittura della configurazione non riuscita: {err}\n\nLe impostazioni non sono state salvate. Controlla i permessi di scrittura su configs/ accanto al programma, o spostalo.',
    },
    "msg.screenshot_failed": {
        "zh": '截屏失败：{err}', "en": 'Screen capture failed: {err}', "ja": '画面キャプチャに失敗：{err}',
        "ru": 'Не удалось захватить экран: {err}', "fr": "Échec de la capture d'écran : {err}", "de": 'Bildschirmaufnahme fehlgeschlagen: {err}',
        "it": 'Cattura schermo fallita: {err}',
    },
    "msg.empty_frame": {
        "zh": '截屏返回空帧，请确认目标窗口没有被最小化。', "en": 'Screen capture returned an empty frame. Make sure the target window is not minimized.', "ja": '空のフレームが返りました。対象ウィンドウが最小化されていないか確認してください。',
        "ru": 'Получен пустой кадр. Убедитесь, что целевое окно не свёрнуто.', "fr": "La capture a renvoyé une image vide. Vérifiez que la fenêtre cible n'est pas réduite.", "de": 'Die Aufnahme lieferte ein leeres Bild. Prüfen Sie, ob das Zielfenster minimiert ist.',
        "it": 'La cattura ha restituito un frame vuoto. Verifica che la finestra non sia ridotta a icona.',
    },
    "msg.calib_window_error": {
        "zh": '标定窗口出错：{err}', "en": 'Calibration window error: {err}', "ja": 'キャリブレーション画面のエラー：{err}',
        "ru": 'Ошибка окна калибровки: {err}', "fr": 'Erreur de la fenêtre de calibration : {err}', "de": 'Fehler im Kalibrierfenster: {err}',
        "it": 'Errore della finestra di calibrazione: {err}',
    },
    "msg.calib_cfg_untrusted": {
        "zh": '这个游戏的配置文件读取失败，为避免覆盖原文件，标定结果不会保存。\n\n原因：{err}\n\n请先修好 configs/ 下的 JSON（或删掉它让程序重建）再重新标定。', "en": "This game's config file could not be read. To avoid overwriting it, the calibration will not be saved.\n\nReason: {err}\n\nFix the JSON under configs/ (or delete it so the program recreates it), then calibrate again.", "ja": 'このゲームの設定ファイルを読み込めませんでした。上書きを避けるため、キャリブレーション結果は保存しません。\n\n理由：{err}\n\nconfigs/ の JSON を修正（または削除して再生成）してから、もう一度実行してください。',
        "ru": 'Не удалось прочитать конфигурацию этой игры. Чтобы не перезаписать файл, результат калибровки не сохраняется.\n\nПричина: {err}\n\nИсправьте JSON в configs/ (или удалите его, чтобы программа создала заново) и повторите калибровку.', "fr": "Le fichier de configuration de ce jeu n'a pas pu être lu. Pour éviter de l'écraser, la calibration ne sera pas enregistrée.\n\nCause : {err}\n\nCorrigez le JSON dans configs/ (ou supprimez-le pour qu'il soit recréé), puis recalibrez.", "de": 'Die Konfigurationsdatei dieses Spiels konnte nicht gelesen werden. Um sie nicht zu überschreiben, wird die Kalibrierung nicht gespeichert.\n\nGrund: {err}\n\nReparieren Sie das JSON unter configs/ (oder löschen Sie es, damit es neu erzeugt wird) und kalibrieren Sie erneut.',
        "it": 'Impossibile leggere il file di configurazione di questo gioco. Per non sovrascriverlo, la calibrazione non verrà salvata.\n\nMotivo: {err}\n\nCorreggi il JSON in configs/ (o eliminalo perché venga ricreato) e ripeti la calibrazione.',
    },
    "msg.calib_not_saved": {
        "zh": '写入配置失败：{err}\n\n标定结果未保存，请检查目录权限。', "en": 'Failed to write the config: {err}\n\nThe calibration was not saved. Check directory permissions.', "ja": '設定の書き込みに失敗：{err}\n\nキャリブレーション結果は保存されていません。ディレクトリの権限を確認してください。',
        "ru": 'Не удалось записать конфигурацию: {err}\n\nРезультат калибровки не сохранён. Проверьте права на каталог.', "fr": "Échec de l'écriture de la configuration : {err}\n\nLa calibration n'a pas été enregistrée. Vérifiez les droits du dossier.", "de": 'Konfiguration konnte nicht geschrieben werden: {err}\n\nDie Kalibrierung wurde nicht gespeichert. Prüfen Sie die Ordnerrechte.',
        "it": 'Scrittura della configurazione non riuscita: {err}\n\nLa calibrazione non è stata salvata. Controlla i permessi della cartella.',
    },
    "msg.mkdir_failed": {
        "zh": '无法创建目录 {path}：{err}', "en": 'Cannot create directory {path}: {err}', "ja": 'ディレクトリを作成できません {path}：{err}',
        "ru": 'Не удалось создать каталог {path}: {err}', "fr": 'Impossible de créer le dossier {path} : {err}', "de": 'Ordner {path} kann nicht erstellt werden: {err}',
        "it": 'Impossibile creare la cartella {path}: {err}',
    },
    "msg.imwrite_failed": {
        "zh": '写入图片失败：{err}', "en": 'Failed to write the image: {err}', "ja": '画像の書き込みに失敗：{err}',
        "ru": 'Не удалось записать изображение: {err}', "fr": "Échec de l'écriture de l'image : {err}", "de": 'Bild konnte nicht geschrieben werden: {err}',
        "it": "Scrittura dell'immagine non riuscita: {err}",
    },
    "msg.imwrite_failed_path": {
        "zh": '写入图片失败（{path}）。请检查目录写权限，或路径里有没有特殊字符。', "en": 'Failed to write the image ({path}). Check write permission, or for special characters in the path.', "ja": '画像の書き込みに失敗（{path}）。書き込み権限、またはパスの特殊文字を確認してください。',
        "ru": 'Не удалось записать изображение ({path}). Проверьте права на запись и спецсимволы в пути.', "fr": "Échec de l'écriture de l'image ({path}). Vérifiez les droits d'écriture ou les caractères spéciaux du chemin.", "de": 'Bild konnte nicht geschrieben werden ({path}). Schreibrechte oder Sonderzeichen im Pfad prüfen.',
        "it": "Scrittura dell'immagine non riuscita ({path}). Controlla i permessi o eventuali caratteri speciali.",
    },
    "msg.need_recognize_first": {
        "zh": '先识别一次再保存', "en": 'Recognize once before saving', "ja": '先に一度認識してください',
        "ru": 'Сначала выполните распознавание', "fr": "Lancez d'abord une reconnaissance", "de": 'Bitte zuerst einmal erkennen',
        "it": 'Prima esegui un riconoscimento',
    },
    "msg.need_balatro_first": {
        "zh": '先识别一次小丑牌画面', "en": 'Recognize a Balatro screen first', "ja": '先にバラトロの画面を認識してください',
        "ru": 'Сначала распознайте экран Balatro', "fr": "Reconnaissez d'abord un écran Balatro", "de": 'Bitte zuerst einen Balatro-Bildschirm erkennen',
        "it": 'Prima riconosci una schermata Balatro',
    },
    "st.recog_incomplete": {
        "zh": '识别不完整（{ms}ms）：{err}', "en": 'Incomplete recognition ({ms}ms): {err}', "ja": '認識が不完全（{ms}ms）：{err}',
        "ru": 'Распознавание неполное ({ms}мс): {err}', "fr": 'Reconnaissance incomplète ({ms}ms) : {err}', "de": 'Erkennung unvollständig ({ms}ms): {err}',
        "it": 'Riconoscimento incompleto ({ms}ms): {err}',
    },
    "st.recog_done": {
        "zh": '识别完成 {ms}ms（截图 {shot} / 定位 {detect}）', "en": 'Recognized in {ms}ms (capture {shot} / locate {detect})', "ja": '認識完了 {ms}ms（キャプチャ {shot} / 位置検出 {detect}）',
        "ru": 'Распознано за {ms}мс (захват {shot} / поиск {detect})', "fr": 'Reconnu en {ms}ms (capture {shot} / localisation {detect})', "de": 'Erkannt in {ms}ms (Aufnahme {shot} / Suche {detect})',
        "it": 'Riconosciuto in {ms}ms (cattura {shot} / ricerca {detect})',
    },
    "st.analyzing": {
        "zh": '{text}，正在分析…', "en": '{text}, analyzing…', "ja": '{text}、分析中…',
        "ru": '{text}, идёт анализ…', "fr": '{text}, analyse en cours…', "de": '{text}, Analyse läuft…',
        "it": '{text}, analisi in corso…',
    },
    "st.no_board": {
        "zh": '\n✗ 没能自动找到棋盘，也没有手动标定。\n  办法：点「手动标定」，在那张截图上点四个角。', "en": '\n✗ Could not locate the board automatically, and there is no manual calibration.\n  Fix: click Calibrate and pick the four corners on that screenshot.', "ja": '\n✗ 盤面を自動検出できず、手動キャリブレーションもありません。\n  対処：「キャリブレーション」を押し、その画面で四隅をクリックしてください。',
        "ru": '\n✗ Не удалось найти доску автоматически, ручной калибровки тоже нет.\n  Что делать: нажмите «Калибровка» и укажите четыре угла на снимке.', "fr": '\n✗ Plateau introuvable automatiquement, et aucune calibration manuelle.\n  Solution : cliquez sur « Calibrer » et désignez les quatre coins.', "de": '\n✗ Brett nicht automatisch gefunden und keine manuelle Kalibrierung.\n  Lösung: auf „Kalibrieren“ klicken und die vier Ecken markieren.',
        "it": '\n✗ Impossibile trovare la scacchiera automaticamente e nessuna calibrazione manuale.\n  Soluzione: premi «Calibra» e indica i quattro angoli.',
    },
    "st.no_areas": {
        "zh": '\n✗ 这个游戏需要区域配置（configs/<游戏>.json 里的 areas）。\n  办法：点「手动标定」，它会让你逐个框选手牌/牌河等区域。', "en": '\n✗ This game needs area config (areas in configs/<game>.json).\n  Fix: click Calibrate — it will ask you to box the hand, river and other areas one by one.', "ja": '\n✗ このゲームには領域設定が必要です（configs/<ゲーム>.json の areas）。\n  対処：「キャリブレーション」で手牌や牌河などの領域を順に囲んでください。',
        "ru": '\n✗ Этой игре нужна настройка областей (areas в configs/<game>.json).\n  Что делать: нажмите «Калибровка» и по очереди обведите руку, реку и другие области.', "fr": '\n✗ Ce jeu nécessite une configuration de zones (areas dans configs/<jeu>.json).\n  Solution : cliquez sur « Calibrer » et encadrez la main, la rivière, etc.', "de": '\n✗ Dieses Spiel braucht Bereichskonfiguration (areas in configs/<Spiel>.json).\n  Lösung: auf „Kalibrieren“ klicken und Hand, Fluss usw. nacheinander einrahmen.',
        "it": '\n✗ Questo gioco richiede la configurazione delle aree (areas in configs/<gioco>.json).\n  Soluzione: premi «Calibra» e inquadra mano, fiume e altre aree.',
    },
    "st.auto_follow_off": {
        "zh": '切换了屏幕，自动跟随已关闭，需要重新勾选', "en": 'Screen changed, auto follow was turned off — tick it again', "ja": '画面を切り替えたため自動追従を解除しました。再度チェックしてください',
        "ru": 'Экран изменён, автослежение отключено — включите снова', "fr": 'Écran changé, le suivi automatique a été désactivé — recochez-le', "de": 'Bildschirm gewechselt, automatisches Folgen wurde ausgeschaltet — bitte erneut aktivieren',
        "it": 'Schermo cambiato, il segui automatico è stato disattivato — riattivalo',
    },
    "st.cfg_read_failed": {
        "zh": '⚠ 读取 configs/{game}.json 失败：{err}\n  将使用默认配置继续。为免覆盖原文件，本次不保存任何标定结果。\n  请手工检查该文件的 JSON 语法后重启。', "en": '⚠ Failed to read configs/{game}.json: {err}\n  Continuing with defaults. To avoid overwriting the file, no calibration will be saved.\n  Check the JSON syntax and restart.', "ja": '⚠ configs/{game}.json の読み込みに失敗：{err}\n  既定値で続行します。上書きを避けるため、キャリブレーション結果は保存しません。\n  JSON の文法を確認して再起動してください。',
        "ru": '⚠ Не удалось прочитать configs/{game}.json: {err}\n  Продолжаем со значениями по умолчанию. Чтобы не перезаписать файл, калибровка не сохраняется.\n  Проверьте синтаксис JSON и перезапустите.', "fr": '⚠ Échec de lecture de configs/{game}.json : {err}\n  Poursuite avec les valeurs par défaut. Pour ne pas écraser le fichier, aucune calibration ne sera enregistrée.\n  Vérifiez la syntaxe JSON puis redémarrez.', "de": '⚠ configs/{game}.json konnte nicht gelesen werden: {err}\n  Es geht mit Standardwerten weiter. Um die Datei nicht zu überschreiben, wird keine Kalibrierung gespeichert.\n  JSON-Syntax prüfen und neu starten.',
        "it": '⚠ Lettura di configs/{game}.json non riuscita: {err}\n  Si continua con i valori predefiniti. Per non sovrascrivere il file, nessuna calibrazione verrà salvata.\n  Controlla la sintassi JSON e riavvia.',
    },
    "st.saved": {
        "zh": '已保存 {path}', "en": 'Saved {path}', "ja": '保存しました {path}',
        "ru": 'Сохранено {path}', "fr": 'Enregistré : {path}', "de": 'Gespeichert: {path}',
        "it": 'Salvato: {path}',
    },
    "st.snapshot_saved": {
        "zh": '已保存截图：{path}', "en": 'Screenshot saved: {path}', "ja": 'スクリーンショットを保存：{path}',
        "ru": 'Снимок сохранён: {path}', "fr": 'Capture enregistrée : {path}', "de": 'Screenshot gespeichert: {path}',
        "it": 'Screenshot salvato: {path}',
    },
    "st.calib_saved": {
        "zh": '标定已保存 {path}', "en": 'Calibration saved {path}', "ja": 'キャリブレーションを保存 {path}',
        "ru": 'Калибровка сохранена {path}', "fr": 'Calibration enregistrée {path}', "de": 'Kalibrierung gespeichert {path}',
        "it": 'Calibrazione salvata {path}',
    },
    "st.calib_done": {
        "zh": '手动标定完成：{path}', "en": 'Manual calibration done: {path}', "ja": '手動キャリブレーション完了：{path}',
        "ru": 'Ручная калибровка выполнена: {path}', "fr": 'Calibration manuelle terminée : {path}', "de": 'Manuelle Kalibrierung fertig: {path}',
        "it": 'Calibrazione manuale completata: {path}',
    },
    "st.baseline_recorded": {
        "zh": '已记录开局基准：小丑牌 {jokers} 张，手牌 {hand} 张', "en": 'Baseline recorded: {jokers} jokers, {hand} cards in hand', "ja": '開始時点を記録：ジョーカー {jokers} 枚、手札 {hand} 枚',
        "ru": 'Базовая линия записана: джокеров {jokers}, карт в руке {hand}', "fr": 'Référence enregistrée : {jokers} jokers, {hand} cartes en main', "de": 'Ausgangswert notiert: {jokers} Joker, {hand} Karten auf der Hand',
        "it": 'Riferimento registrato: {jokers} jolly, {hand} carte in mano',
    },
    "st.source_auto": {
        "zh": '自动定位', "en": 'auto-located', "ja": '自動検出',
        "ru": 'автоопределение', "fr": 'localisation auto', "de": 'automatisch gefunden',
        "it": 'localizzazione auto',
    },
    "st.source_manual": {
        "zh": '手动标定', "en": 'manual calibration', "ja": '手動キャリブレーション',
        "ru": 'ручная калибровка', "fr": 'calibration manuelle', "de": 'manuelle Kalibrierung',
        "it": 'calibrazione manuale',
    },
    "st.source_areas": {
        "zh": '区域配置', "en": 'area config', "ja": '領域設定',
        "ru": 'настройка областей', "fr": 'zones configurées', "de": 'Bereichskonfiguration',
        "it": 'aree configurate',
    },
    "ui.mode_board": {
        "zh": '棋盘 {rows}×{cols}，自动定位', "en": 'Board {rows}×{cols}, auto-located', "ja": '盤面 {rows}×{cols}、自動検出',
        "ru": 'Доска {rows}×{cols}, автоопределение', "fr": 'Plateau {rows}×{cols}, localisation auto', "de": 'Brett {rows}×{cols}, automatisch gefunden',
        "it": 'Scacchiera {rows}×{cols}, localizzazione auto',
    },
    "ui.mode_areas": {
        "zh": '区域识别，需先标定 areas', "en": 'Area mode — configure areas first', "ja": '領域認識（先に areas を設定）',
        "ru": 'Режим областей — сначала настройте areas', "fr": "Mode zones — configurez d'abord les areas", "de": 'Bereichsmodus — zuerst areas konfigurieren',
        "it": 'Modalità aree — configura prima le areas',
    },
    "ui.timing": {
        "zh": '{source}  {detect}ms · 总计 {total}ms', "en": '{source}  {detect}ms · total {total}ms', "ja": '{source}  {detect}ms · 合計 {total}ms',
        "ru": '{source}  {detect}мс · всего {total}мс', "fr": '{source}  {detect}ms · total {total}ms', "de": '{source}  {detect}ms · gesamt {total}ms',
        "it": '{source}  {detect}ms · totale {total}ms',
    },
    "ui.stones": {
        "zh": '黑 {black} 子 / 白 {white} 子', "en": 'Black {black} / White {white}', "ja": '黒 {black} 子 / 白 {white} 子',
        "ru": 'Чёрных {black} / белых {white}', "fr": 'Noirs {black} / blancs {white}', "de": 'Schwarz {black} / Weiß {white}',
        "it": 'Neri {black} / bianchi {white}',
    },
    "ui.turn_move": {
        "zh": '该{turn}走{who}', "en": '{turn} to move{who}', "ja": '{turn}の番{who}',
        "ru": 'Ход {turn}{who}', "fr": '{turn} au trait{who}', "de": '{turn} am Zug{who}',
        "it": '{turn} al tratto{who}',
    },
    "ui.who_you": {
        "zh": '（你）', "en": ' (you)', "ja": '（あなた）',
        "ru": ' (вы)', "fr": ' (vous)', "de": ' (Sie)',
        "it": ' (tu)',
    },
    "ui.who_opp": {
        "zh": '（对手）', "en": ' (opponent)', "ja": '（相手）',
        "ru": ' (соперник)', "fr": ' (adversaire)', "de": ' (Gegner)',
        "it": ' (avversario)',
    },
    "ui.pieces": {
        "zh": '棋子 {n} 个', "en": '{n} pieces', "ja": '駒 {n} 個',
        "ru": 'Фигур: {n}', "fr": '{n} pièces', "de": '{n} Figuren',
        "it": '{n} pezzi',
    },
    "ui.uncertain": {
        "zh": '⚠ {n} 格没认出', "en": '⚠ {n} cells unrecognized', "ja": '⚠ {n} マス未認識',
        "ru": '⚠ Не распознано клеток: {n}', "fr": '⚠ {n} cases non reconnues', "de": '⚠ {n} Felder nicht erkannt',
        "it": '⚠ {n} caselle non riconosciute',
    },
    "ui.melds": {
        "zh": '副露：{list}', "en": 'Melds: {list}', "ja": '副露：{list}',
        "ru": 'Мелды: {list}', "fr": 'Combinaisons : {list}', "de": 'Meld: {list}',
        "it": 'Combinazioni: {list}',
    },
    "ui.dora": {
        "zh": '宝牌指示：{list}', "en": 'Dora indicators: {list}', "ja": 'ドラ表示：{list}',
        "ru": 'Индикаторы дор: {list}', "fr": 'Indicateurs de dora : {list}', "de": 'Dora-Anzeiger: {list}',
        "it": 'Indicatori dora: {list}',
    },
    "ui.current_hand": {
        "zh": '当前牌型：{hand}', "en": 'Current hand: {hand}', "ja": '現在の役：{hand}',
        "ru": 'Текущая комбинация: {hand}', "fr": 'Main actuelle : {hand}', "de": 'Aktuelle Hand: {hand}',
        "it": 'Mano attuale: {hand}',
    },
    "ui.color_black": {
        "zh": '黑棋', "en": 'Black', "ja": '黒番',
        "ru": 'Чёрные', "fr": 'Noirs', "de": 'Schwarz',
        "it": 'Neri',
    },
    "ui.color_white": {
        "zh": '白棋', "en": 'White', "ja": '白番',
        "ru": 'Белые', "fr": 'Blanc', "de": 'Weiß',
        "it": 'Bianchi',
    },
    "an.kata_move": {
        "zh": 'KataGo 推荐：{move}', "en": 'KataGo suggests {move}', "ja": 'KataGo の推奨：{move}',
        "ru": 'KataGo рекомендует {move}', "fr": 'KataGo propose {move}', "de": 'KataGo empfiehlt {move}',
        "it": 'KataGo suggerisce {move}',
    },
    "an.kata_pass": {
        "zh": 'KataGo：本步建议 pass', "en": 'KataGo: pass is best here', "ja": 'KataGo：ここはパス推奨',
        "ru": 'KataGo: здесь лучше пас', "fr": 'KataGo : passer est préférable ici', "de": 'KataGo: hier ist Passen am besten',
        "it": 'KataGo: qui conviene passare',
    },
    "an.kata_error": {
        "zh": 'KataGo：{err}', "en": 'KataGo: {err}', "ja": 'KataGo：{err}',
        "ru": 'KataGo: {err}', "fr": 'KataGo : {err}', "de": 'KataGo: {err}',
        "it": 'KataGo: {err}',
    },
    "an.mortal_suggest": {
        "zh": 'Mortal 建议打 {tile}（置信 {prob}）', "en": 'Mortal suggests discarding {tile} (confidence {prob})', "ja": 'Mortal の推奨：{tile} を切る（確信度 {prob}）',
        "ru": 'Mortal советует сбросить {tile} (уверенность {prob})', "fr": "Mortal propose d'écarter {tile} (confiance {prob})", "de": 'Mortal empfiehlt {tile} abzuwerfen (Konfidenz {prob})',
        "it": 'Mortal suggerisce di scartare {tile} (confidenza {prob})',
    },
    "an.mortal_suggest_plain": {
        "zh": 'Mortal 建议打 {tile}', "en": 'Mortal suggests discarding {tile}', "ja": 'Mortal の推奨：{tile} を切る',
        "ru": 'Mortal советует сбросить {tile}', "fr": "Mortal propose d'écarter {tile}", "de": 'Mortal empfiehlt {tile} abzuwerfen',
        "it": 'Mortal suggerisce di scartare {tile}',
    },
    "an.hint_engine_go": {
        "zh": '围棋胜率靠估算，接 KataGo 会更准（--engine）。', "en": 'Go win rate is estimated; hooking up KataGo makes it exact (--engine).', "ja": '囲碁の勝率は推定です。KataGo を接続すると正確になります（--engine）。',
        "ru": 'Вероятность победы в го оценочная; с KataGo она будет точной (--engine).', "fr": 'Le taux de victoire au go est estimé ; avec KataGo il devient exact (--engine).', "de": 'Die Go-Gewinnrate ist geschätzt; mit KataGo wird sie exakt (--engine).',
        "it": 'La percentuale di vittoria a go è stimata; con KataGo diventa esatta (--engine).',
    },
    "an.hint_engine_chess": {
        "zh": '中残局的多步变化要接 Pikafish / Stockfish（--engine）。', "en": 'Multi-move lines in the middlegame/endgame need Pikafish / Stockfish (--engine).', "ja": '中盤・終盤の多手読みには Pikafish / Stockfish が必要です（--engine）。',
        "ru": 'Многоходовые варианты в миттельшпиле и эндшпиле требуют Pikafish / Stockfish (--engine).', "fr": 'Les variantes longues en milieu/fin de partie demandent Pikafish / Stockfish (--engine).', "de": 'Mehrzügige Varianten im Mittel-/Endspiel brauchen Pikafish / Stockfish (--engine).',
        "it": 'Le varianti lunghe a metà/fine partita richiedono Pikafish / Stockfish (--engine).',
    },
    "an.who_you": {
        "zh": '你 {rate}', "en": 'you {rate}', "ja": 'あなた {rate}',
        "ru": 'вы {rate}', "fr": 'vous {rate}', "de": 'Sie {rate}',
        "it": 'tu {rate}',
    },
    "an.who_opp": {
        "zh": '对手 {rate}', "en": 'opponent {rate}', "ja": '相手 {rate}',
        "ru": 'соперник {rate}', "fr": 'adversaire {rate}', "de": 'Gegner {rate}',
        "it": 'avversario {rate}',
    },
    "bal.best_play": {
        "zh": '出满 5 张（期望 {ev} 分）', "en": 'Play all 5 (expected {ev} points)', "ja": '5 枚出す（期待 {ev} 点）',
        "ru": 'Сыграть все 5 (ожидание {ev} очков)', "fr": 'Jouer les 5 (attendu {ev} points)', "de": 'Alle 5 spielen (erwartet {ev} Punkte)',
        "it": 'Gioca tutte e 5 (attesi {ev} punti)',
    },
    "bal.play_detail": {
        "zh": '{cards} · {chips} 筹码 × {mult}', "en": '{cards} · {chips} chips × {mult}', "ja": '{cards} · {chips} チップ × {mult}',
        "ru": '{cards} · {chips} фишек × {mult}', "fr": '{cards} · {chips} jetons × {mult}', "de": '{cards} · {chips} Chips × {mult}',
        "it": '{cards} · {chips} gettoni × {mult}',
    },
    "bal.play_xmult": {
        "zh": '{detail} × {x} 倍乘', "en": '{detail} × {x} mult', "ja": '{detail} × {x} 倍',
        "ru": '{detail} × {x} множитель', "fr": '{detail} × {x} multiplicateur', "de": '{detail} × {x} Mult',
        "it": '{detail} × {x} moltiplicatore',
    },
    "bal.play_title": {
        "zh": '{hand}\u3000{score} 分', "en": '{hand}  {score} pts', "ja": '{hand}\u3000{score} 点',
        "ru": '{hand}  {score} очк.', "fr": '{hand}  {score} pts', "de": '{hand}  {score} Pkt.',
        "it": '{hand}  {score} pti',
    },
    "st.screen_label": {
        "zh": "屏幕 {device}  {width}×{height}", "en": "Screen {device}  {width}×{height}", "ja": "画面 {device}  {width}×{height}",
        "ru": "Экран {device}  {width}×{height}", "fr": "Écran {device}  {width}×{height}",
        "de": "Bildschirm {device}  {width}×{height}", "it": "Schermo {device}  {width}×{height}",
    },
    "an.river_sep": {
        "zh": "，", "en": ", ", "ja": "、",
        "ru": ", ", "fr": ", ", "de": ", ", "it": ", ",
    },
    "an.who_self": {
        "zh": "自己", "en": "you", "ja": "自分", "ru": "вы", "fr": "vous", "de": "Sie", "it": "tu",
    },
    "an.who_right": {
        "zh": "下家", "en": "right", "ja": "下家", "ru": "справа", "fr": "joueur à droite",
        "de": "rechts", "it": "a destra",
    },
    "an.who_across": {
        "zh": "对家", "en": "across", "ja": "対面", "ru": "напротив", "fr": "en face",
        "de": "gegenüber", "it": "di fronte",
    },
    "an.who_left": {
        "zh": "上家", "en": "left", "ja": "上家", "ru": "слева", "fr": "joueur à gauche",
        "de": "links", "it": "a sinistra",
    },
    "mj.discard": {
        "zh": "{who}打出 {tiles}", "en": "{who} discarded {tiles}", "ja": "{who}が {tiles} を切った",
        "ru": "{who} сбросил {tiles}", "fr": "{who} a défaussé {tiles}",
        "de": "{who} hat {tiles} abgeworfen", "it": "{who} ha scartato {tiles}",
    },
    "mj.meld": {
        "zh": "{who}副露 {tiles}", "en": "{who} melded {tiles}", "ja": "{who}が {tiles} を鳴いた",
        "ru": "{who} открыл {tiles}", "fr": "{who} a exposé {tiles}",
        "de": "{who} hat {tiles} gemeldet", "it": "{who} ha esposto {tiles}",
    },
    "mj.you_discard": {
        "zh": "你打出 {tiles}", "en": "You discarded {tiles}", "ja": "あなたが {tiles} を切った",
        "ru": "Вы сбросили {tiles}", "fr": "Vous avez défaussé {tiles}",
        "de": "Sie haben {tiles} abgeworfen", "it": "Hai scartato {tiles}",
    },
    "mj.you_draw": {
        "zh": "你摸到 {tiles}", "en": "You drew {tiles}", "ja": "あなたが {tiles} を引いた",
        "ru": "Вы взяли {tiles}", "fr": "Vous avez pioché {tiles}",
        "de": "Sie haben {tiles} gezogen", "it": "Hai pescato {tiles}",
    },
}
