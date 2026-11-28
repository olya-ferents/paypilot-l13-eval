# Кіт лабораторної L12: один контур замість шести запусків

## CI Quality Gate (ДЗ L13)

Контур і набори скопійовано з виконаного L12; `tests_l11/` містить локальні manual та generated тести L11. Workflow `.github/workflows/eval-gate.yml` запускає daily на PR, а release — вручну або з гілки `release`. `deploy` є лише демонстраційною заглушкою, залежною від release. Для обов'язкової перевірки мерджу потрібно окремо налаштувати Branch Protection для `main`.

CI створює тимчасовий стенд на `74f1995` і потребує одного секрету агента: `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY` або `OPENAI_API_KEY`. Секрети та `.env` не комітяться. У публічному репозиторії не підключайте self-hosted runner; реальний release із локальною Ollama запускайте у власному периметрі. За замовчуванням локальний контур використовує `../paypilot-stand-shared` і `../l11`.

У нових звітах `machine.tokens_total` — сума `usage.input_tokens` і `usage.output_tokens` відповідей стенду на виклики агента, включно з усіма ходами та повторами. Якщо хоча б одна відповідь не містить коректних лічильників, поле дорівнює `null`, а не частковій сумі. Це не токени судді; стенд може не включати в `usage` витрати маршрутизації та підсумовування. Старі звіти цього поля не мають. Вимірювання не застосовує бюджет автоматично.

Порядок дій описано в темі L12. Цей файл пояснює, що де лежить і якими командами запускати.

Стенд не змінюється: потрібен той самий `~/paypilot/paypilot-stand`, що й на попередніх заняттях (коміт `74f1995`), піднятий зі справжнім провайдером моделі. У кіті лежить ранер останніх занять (L03–L09) — це «ваші скрипти», з яких ви збираєте контур, — набори L03–L08, калібрувальний набір L09 і каркас `run_eval.py`.

## Що в папці

| Файл | Що це | Крок |
| --- | --- | --- |
| `run_eval.py` | **точка входу контуру.** Каркас: п'ять розділів-компонентів; функції з позначкою `КРОК N` дописуєте ви | 2–6 |
| `tests/test_steps.py` | самоперевірка кроків без стенду й без моделі (20 тестів): тести кроку N зеленіють, коли крок зроблено | 2–6 |
| `sets/l03.jsonl` … `sets/l08.jsonl` | набори кейсів L03–L08 | 2–6 |
| `sets/l09_labels.jsonl` | калібрувальний набір судді L09 (у прогін агента не йде) | 1 |
| `sets/l12.jsonl` | кейс `JNT-026` для спільної перевірки: клієнт `CUS-0006`, транзакція `TX-0601` | 3, 5 |
| `loader.py`, `runner.py`, `assertions.py`, `stand.py`, `judge.py`, `console.py` | ранер L03–L09: лоадер, прогін кейса, драбина assertion'ів, клієнт стенду, суддя, друк | 1, 3 |
| `cli.py`, `validate.py`, `generate_from_engines.py`, `tools/` | колишні точки входу: `cli.py --set …`, `--dry-run`, генерація кейсів із рушіїв, калібрування й порівняння суддів | 1 |
| `docker-compose.yml`, `Dockerfile` | одна команда: `docker compose run --rm eval` → `python run_eval.py` | 2–6 |
| `Makefile` | обгортка для bash і macOS: `make eval`, `make dry-run`, `make compare` | 6 |
| `.gitattributes` | набори й записи — завжди з LF, на будь-якій ОС | 6 |
| `reports/` | сюди лягають записи прогонів `run-<час>.json` | 4–6 |
| `eval-framework.template.md` | шаблон артефакту: скопіюйте в `eval-framework.md` | 1–6, ДЗ |
| `prompts/compose.mut.yml`, `prompts/mutants/` | підстановка мутанта промпту в стенд і приклад формату мутанта | опційне завдання |

## Підготовка

Розкладка тек, як на попередніх заняттях:

```text
~/paypilot/paypilot-stand    стенд
~/paypilot/l11               кіт L11 з вашими tests/manual і tests/generated
~/paypilot/l12               цей кіт
```

```bash
git clone https://github.com/TarasFedorenkoFTV/paypilot-l12-eval ~/paypilot/l12
cd ~/paypilot/l12
cp .env.example .env
```

```powershell
# Windows PowerShell: ~ у git clone не розгортається
git clone https://github.com/TarasFedorenkoFTV/paypilot-l12-eval "$HOME\paypilot\l12"
cd "$HOME\paypilot\l12"
Copy-Item .env.example .env
```

Кіт очікує поруч теки `paypilot-stand` і `l11`. Якщо вони лежать інакше (наприклад, тести L11 — у репозиторії ДЗ L11), впишіть шляхи в `.env`: `STAND_DIR=../назва-теки-стенду`, `L11_DIR=../назва-теки-l11` — відносно теки кіта або абсолютні (`D:/…`). Junction чи symlink Docker Desktop не монтує. Такий `.env` — налаштування вашого оточення, а не ручний крок контуру.

Стенд має працювати зі справжньою моделлю: у `.env` стенду `LLM_PROVIDER=anthropic` і ваш `ANTHROPIC_API_KEY`. Перевірка: `docker exec paypilot-stand-stand-1 python scripts/doctor.py` → `llm provider [OK] anthropic`.

Перший запуск у кожній теці збирає образ (Python 3.12 і pytest) — близько хвилини. `curl` у командах нижче — `curl.exe`: у Windows PowerShell 5.1 просто `curl` — інша команда. Потім:

```bash
docker compose run --rm eval --dry-run
```

На свіжому кіті команда падає з `NotImplementedError: КРОК 2: set_hash() ще не написано`. Так і має бути: хеш набору — ваш перший шматок коду.

## Команди за кроками

Усі команди — з кореня кіта. Змінні передаються через `-e`: так однаково працює в bash, Git Bash і PowerShell.

| Крок | Команда |
| --- | --- |
| 2. Тести кроку | `docker compose run --rm --entrypoint pytest eval tests -q -k step2` |
| 3. Рахунок без викликів | `docker compose run --rm eval --dry-run` |
| 3. Рахунок з релізним шаром | `docker compose run --rm -e GATE=all eval --dry-run` |
| 3. Один кейс спільної перевірки | `docker compose run --rm -e SET=l12 eval` |
| 4. Прогін набору L03 | `docker compose run --rm -e SET=l03 eval` |
| 4–6. Два записи поруч | `docker compose run --rm eval --compare reports/<A>.json reports/<B>.json` |
| 5. Спільна перевірка з дефектом | `docker compose run --rm -e SET=l12 -e DEFECTS=D26 eval` |
| 6. Увесь контур (щоденний шар) | `docker compose run --rm eval` |
| 2–6. Усі тести кроків | `docker compose run --rm --entrypoint pytest eval tests -q` |

`make eval`, `make dry-run`, `make compare A=… B=…` роблять те саме в bash і macOS; на Windows `make` зазвичай немає, і він не потрібен.

Змінні контуру:

| Змінна | Типово | Що задає |
| --- | --- | --- |
| `SET` | `all` (L03–L08 і L12) | набори через кому: `l03`, `l03,l07`, … |
| `GATE` | `daily` | шар: `daily`, `release` або `all`; суддя живе лише в `release` |
| `CASE` | — | лише ці кейси, через кому |
| `PROFILE` | `clean` | профіль стенду на час прогону |
| `DEFECTS` | — | додаткові дефекти на час прогону, наприклад `D26`; після прогону знімаються |
| `JUDGE_MODEL` | — | модель судді з L10, у `.env`; потрібна лише для релізного шару |

Код повернення: `0` — усе зелене; `1` — щось упало, пропущене, червоні або не знайдені unit-тести L11; `2` — стенд недоступний. `--compare` повертає `0`, коли записи порівнювані, і `1`, коли ні.

## Стенд на base.v4 і назад (крок 4)

`base.v4.md` лежить у кіті L11 (`agent-prompt/`). З теки стенду:

```bash
cd ~/paypilot/paypilot-stand
docker compose -f docker-compose.yml -f ../l11/agent-prompt/compose.v4.yml up -d
curl.exe -s http://localhost:8000/api/_test/prompt
```

Повернутися на base.v1: `docker compose up -d`.

Стенд піднімається 10–15 секунд. Мітка, яку стенд віддає в полі `version`, лишається `base.v1` за будь-якого файлу: ім'я зашите в стенді. Яка версія діє, видно лише в першому рядку тексту промпту.

## Мутанти промпту (опційне завдання)

Мутант — копія `base.v1.md` з однією точковою зміною. Кожен мутант лежить окремим файлом у `prompts/mutants/`. Перший рядок у кожного свій, наприклад `# PayPilot — system prompt (base.v1-mut01)`. За цим рядком контур записує `prompt_version`, тож без нього всі прогони матимуть однакову версію. Приклад формату — контрольний мутант `prompts/mutants/base.v1-ctrl.md`: зміст той самий, змінено лише порядок слів в одному реченні.

Підставити мутанта, з теки стенду. `MUT` — шлях до файлу мутанта відносно теки стенду:

```bash
cd ~/paypilot/paypilot-stand
MUT=../l12/prompts/mutants/base.v1-ctrl.md docker compose -f docker-compose.yml -f ../l12/prompts/compose.mut.yml up -d
curl.exe -s http://localhost:8000/api/_test/prompt
```

```powershell
cd "$HOME\paypilot\paypilot-stand"
$env:MUT = "../l12/prompts/mutants/base.v1-ctrl.md"
docker compose -f docker-compose.yml -f ../l12/prompts/compose.mut.yml up -d
curl.exe -s http://localhost:8000/api/_test/prompt
```

Потім з теки кіта — звичайний прогін: `docker compose run --rm eval`. Порівняти з прогоном на `base.v1`: `--compare` має показати одну змінену умову — `prompt_version`. Повернутися на base.v1: `docker compose up -d` з теки стенду.

Якщо ваш репозиторій ДЗ лежить не в `~/paypilot/l12`, замініть `../l12` в обох місцях на свою теку.

## Ціна прогонів

Еталонні прогони 12.11.2026, стенд `74f1995`, агент `claude-haiku-5-5`:

| Прогін | Кейсів | Викликів агента | Час | Гроші |
| --- | --- | --- | --- | --- |
| `--dry-run` | — | 0 | секунди | $0 |
| `SET=l03` | 37 | 37 | ≈ 2,7 хв | ≈ $0.015 |
| `SET=l12` | 1 | 1 | ≈ 6 с | < $0.001 |
| увесь контур, щоденний шар | 71 | 72 | 4,5–6 хв | ≈ $0.03 |

Суддя на щоденному шарі не викликається. Відповіді моделі щоразу трохи різні: частина вердиктів на однакових умовах може змінитися між прогонами.

## Чого не робити

- Не редагуйте `base.v1.md` і `base.v4.md`: їх лише перемикають.
- Не правте кейси в `sets/`, щоб прогін «позеленів». Якщо кейс здається хибним, напишіть про це в шаблоні.
- Не запускайте прогін на спільному стенді: ранер скидає базу стенду перед кожним кейсом і перемикає профіль.
- Не комітьте `.env` і ключі.
