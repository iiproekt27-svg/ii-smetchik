"""Перевод встроенных английских надписей Streamlit на русский.

У Streamlit нет локализации, поэтому небольшой скрипт на странице заменяет известные английские
строки (кнопки загрузки, подсказки таблиц, индикатор «Running…») и следит за новыми элементами.
"""
import json

import streamlit.components.v1 as components

# Точные строки (текст элемента, title, aria-label, placeholder)
EXACT = {
    "Upload": "Загрузить",
    "Browse files": "Выбрать файлы",
    "Drag and drop file here": "Перетащите файл сюда",
    "Drag and drop files here": "Перетащите файлы сюда",
    "Download as CSV": "Скачать CSV",
    "Download": "Скачать",
    "Search": "Поиск",
    "Fullscreen": "Во весь экран",
    "Close fullscreen": "Выйти из полноэкранного режима",
    "Add row": "Добавить строку",
    "Delete row": "Удалить строку",
    "Delete rows": "Удалить строки",
    "Delete selected rows": "Удалить выбранные строки",
    "Show/hide columns": "Показать/скрыть столбцы",
    "Running...": "Выполняется…",
    "Running…": "Выполняется…",
    "Stop": "Стоп",
    "Rerun": "Обновить",
    "Choose an option": "Выберите вариант",
    "No results": "Ничего не найдено",
    "No options to select.": "Нет вариантов",
    "Press Enter to apply": "Нажмите Enter, чтобы применить",
    "Press Ctrl+Enter to apply": "Нажмите Ctrl+Enter, чтобы применить",
    "Press ⌘+Enter to apply": "Нажмите ⌘+Enter, чтобы применить",
    "Remove file": "Удалить файл",
    "Delete": "Удалить",
    "Clear": "Очистить",
    "Increment": "Увеличить",
    "Decrement": "Уменьшить",
    "Connecting": "Подключение",
    "Please wait...": "Подождите…",
    "Collapse sidebar": "Свернуть панель",
    "Expand sidebar": "Развернуть панель",
    "Help": "Справка",
    "file upload": "загрузка файла",
    "System": "Как в системе",
    "Light": "Светлая",
    "Dark": "Тёмная",
    "About": "О программе",
    "Settings": "Настройки",
    "Print": "Печать",
    "Record a screencast": "Записать экран",
    "Clear cache": "Очистить кэш",
    "Main menu": "Главное меню",
    "Close": "Закрыть",
    "Sidebar": "Боковая панель",
    "Skip to main content": "Перейти к содержимому",
    "Link to heading": "Ссылка на заголовок",
    "Show data": "Показать данные",
    "Copy Vega-Lite spec": "Копировать описание диаграммы",
    "Save as PNG": "Сохранить как PNG",
    "Save as SVG": "Сохранить как SVG",
    "View source": "Показать исходник",
    "Open in Vega Editor": "Открыть в редакторе Vega",
    "Copy to clipboard": "Копировать",
    "Copied!": "Скопировано!",
}
# Шаблоны: «200MB per file • CSV, XLSX», «Limit 200MB per file • …», «Showing page 1 of 2»
PATTERNS = [
    [r"^Limit (\d+)\s?MB per file", "Не больше $1 МБ на файл"],
    [r"^(\d+)\s?MB per file", "До $1 МБ на файл"],
    [r"^Showing page (\d+) of (\d+)$", "Страница $1 из $2"],
    [r"^Made with Streamlit (v[\d.]+)$", "Сделано на Streamlit $1"],
    [r"^Help for (.+)$", "Справка: $1"],
    [r"^(\d+) rows?$", "$1 стр."],
]

_JS = """
<script>
(function () {
  const doc = window.parent.document;
  doc.documentElement.lang = "ru";
  const EXACT = %s, PATTERNS = %s.map(([p, r]) => [new RegExp(p), r]);
  function tr(s) {
    if (!s) return s;
    const t = s.trim();
    if (EXACT[t]) return s.replace(t, EXACT[t]);
    for (const [re, rep] of PATTERNS) if (re.test(t)) return s.replace(t, t.replace(re, rep));
    return s;
  }
  function walk(root) {
    const it = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let n; while ((n = it.nextNode())) { const v = tr(n.nodeValue); if (v !== n.nodeValue) n.nodeValue = v; }
    root.querySelectorAll && root.querySelectorAll("[title],[aria-label],[placeholder]").forEach(el => {
      for (const a of ["title", "aria-label", "placeholder"]) {
        const v = el.getAttribute(a); if (v) { const t = tr(v); if (t !== v) el.setAttribute(a, t); }
      }
    });
  }
  if (!window.parent.__ruUi) {
    window.parent.__ruUi = new MutationObserver(ms => ms.forEach(m => {
      if (m.type === "characterData") { const v = tr(m.target.nodeValue); if (v !== m.target.nodeValue) m.target.nodeValue = v; }
      m.addedNodes && m.addedNodes.forEach(x => x.nodeType === 1 ? walk(x) : (x.nodeType === 3 && (x.nodeValue = tr(x.nodeValue))));
      if (m.type === "attributes") walk(m.target.parentNode || m.target);
    }));
    window.parent.__ruUi.observe(doc.body, {childList: true, subtree: true, characterData: true,
                                             attributes: true, attributeFilter: ["title", "aria-label", "placeholder"]});
  }
  walk(doc.body);
})();
</script>
"""


def russify():
    """Вставляет скрипт перевода (невидимый, высота 0)."""
    components.html(_JS % (json.dumps(EXACT, ensure_ascii=False), json.dumps(PATTERNS)), height=0)
