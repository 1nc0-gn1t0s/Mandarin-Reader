# Mandarin Reader

Браузерный тренажёр чтения вслух на китайском: текст с переключаемым пиньинем,
живая кривая высоты тона, подсветка иероглифов по ходу чтения.

## Запуск
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Открыть http://localhost:8000 (микрофон работает на localhost без HTTPS).

## Структура
- `app/text_utils.py` — текст -> иероглифы + пиньинь + тон (pypinyin)
- `app/main.py` — FastAPI: `/api/annotate`, WebSocket `/ws/audio`
- `static/` — фронтенд: `app.js` (UI, F0, WebSocket), `worklet.js` (захват аудио)

## Что уже работает
- ввод текста, пиньинь: полный / только тоны / скрыть
- микрофон, живая кривая F0 (простая автокорреляция)
- поток аудио на сервер по WebSocket (сервер пока лишь буферизует)
- `setCharScore(i, 0..1)` красит иероглиф; сервер может слать `{"type":"score","index":i,"score":0.8}`

## Дальше (мой план)
1. Тест API оценки на своих записях (Azure / iFlytek), сохранить примеры
2. Сервер: VAD -> фразы -> выравнивание по слогам -> оценка -> `score`-события
3. Паузы и темп, SQLite для сессий и прогресса
4. Сандхи в `text_utils.py`, YIN вместо автокорреляции
5. Деплой, README с GIF и схемой, замер задержки и точности
