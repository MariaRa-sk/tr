# Живые правки на защите проекта Funny

Тренировочная инструкция по 30 карточкам из памятки. Номера совпадают с номерами в банке заданий. В каждой карточке указаны файл, место вставки или замены, пример для запуска и ожидаемый результат.

- Лексер и парсер — [1](#card-1), [2](#card-2), [3](#card-3), [4](#card-4), [5](#card-5), [6](#card-6)
- Семантический анализ — [7](#card-7), [8](#card-8), [9](#card-9)
- Интерпретатор HW4 — [10](#card-10), [11](#card-11), [12](#card-12)
- Трёхадресный код — [13](#card-13), [14](#card-14), [15](#card-15)
- Управляющий граф — [16](#card-16), [17](#card-17), [18](#card-18)
- Оптимизации — [19](#card-19), [20](#card-20), [21](#card-21)
- Байткод и рантайм — [22](#card-22), [23](#card-23), [24](#card-24)
- Тесты и инфраструктура — [25](#card-25), [26](#card-26), [27](#card-27)
- Инварианты и Z3 — [28](#card-28), [29](#card-29), [30](#card-30)

## Подготовка к тренировке

Команды ниже рассчитаны на Bash. Начни из корня репозитория, где рядом находятся project и HW4_IR. Для каждой карточки с правкой компилятора начинай со свежей временной копии. В пунктах «вставь» сохраняй отступы Python. Пункты «замени» относятся только к названной строке или блоку.

```bash
cd '/home/victoria/labsтрансляцияиверификация'
work=$(mktemp -d)
cp -R project HW4_IR "$work/"
cd "$work"
mkdir -p project/build
p=project/build/demo.funny
python3 -B project/tests/run_tests.py
```

В карточках фрагмент на Funny можно сохранить в $p, если не указан другой файл. Простой исходник выглядит как main() returns r:int { r = 7; }. В памятке встречается :=, в проектах Funny используется =. Во время тренировки сначала воспроизведи результат или ошибку, потом внеси одну правку, запусти тот же пример и покажи разницу. Полный набор тестов можно запустить в конце, а для демонстрации сначала проверять один быстрый сценарий.

## Лексер и парсер

<a id="card-1"></a>

### 1. Оператор != от токена до AST

Сохрани пример целиком в `project/build/demo.funny` (`$p`).

```funny
main(a:int, b:int) returns r:int {
    if (a != b) r = 1; else r = 0;
}
```

В текущей версии `!=` уже поддерживается. Если в выданной копии поддержку убрали, восстанови две записи рядом с `==`.

- В `HW4_IR/funny_lexer.py` в списке `OPERATORS` добавь `('!=', 'NEQ'),`.
- В `project/funny_syntax.py` в словаре `PRECEDENCE` добавь `"!=": 4,`. В `Parser.expression` будет использована общая строка построения бинарного узла.

```python
left = Expr(token, "binary", op, (left, right))
```

Если попросят добавить альтернативное написание `<>`, открой `project/funny_syntax.py`. В `project_dfa` вставь строку сразу после словаря `additions`, перед циклом `for priority, ...`.

```python
    additions["<>"] = "NEQ"
```

В том же файле в `Parser.expression` вставь блок после строки `op = "->" if self.token.kind == "IMPLIES" else self.token.lexeme.lower()` и перед `precedence = PRECEDENCE.get(op, 0)`.

```python
            if op == "<>":
                op = "!="
```

Если проверяешь вариант с `<>`, замени оператор в `demo.funny` на `<>`. В обоих вариантах должен появиться токен `NEQ` и узел `binary` со значением `!=`.

**Запуск и мини-тест**

```bash
python3 -B project/funny.py tokens "$p" | grep NEQ
python3 -B project/funny.py ast "$p"
test "$(python3 -B project/funny.py run "$p" --args 2 3)" = 1
test "$(python3 -B project/funny.py run "$p" --args 2 2)" = 0
python3 -B project/tests/run_tests.py
```

Первые две команды показывают токен и AST. Следующие две сверяют результаты для разных и равных аргументов. `test` при совпадении завершается с кодом `0`.

<a id="card-2"></a>

### 2. Строчные комментарии //

Код для проверки вставь в project/build/demo.funny.

```funny
main() returns r:int {
    // комментарий с русским текстом
    r = 7;
}
```

Место правки. В HW4_IR/funny_lexer.py открой build_funny и найди add_rule('WS', ...). Если правило комментариев убрано, сразу после правила пробелов вставь этот блок. В текущем коде он уже есть.

```python
    add_rule('COMMENT',
             Cat(Literal('//'), Star(CharClass(COMMENT_CHARS))),
             skip=True)
```

Русский текст обрабатывается в project/funny_syntax.py. В tokenize перед созданием scanner должна стоять функция ниже, а scanner должен получать текст после замены. В текущем файле проверь этот блок целиком, не добавляй второй экземпляр.

```python
    def mask_comment(match):
        comment_or_string = match.group()
        if comment_or_string.startswith("//"):
            return NON_ASCII.sub(" ", comment_or_string)
        return comment_or_string

    scanner = Lexer(COMMENTS_OR_STRINGS.sub(mask_comment, source))
```

Проверка. В дампе нет COMMENT, у r позиция 3:5, JVM печатает 7.

```bash
python3 -B project/funny.py tokens "$p" | grep '3:5 IDENT "r"'
python3 -B project/funny.py run "$p"
```

<a id="card-3"></a>

### 3. Номер строки в ошибке разбора

Код для вставки. В project/funny_syntax.py открой Parser.fail. Оставь строку found = ... и замени следующую строку raise на весь блок ниже. Английская часть сохраняет совместимость с существующими проверками.

```python
        where = f"строка {self.token.line}, позиция {self.token.col}"
        reason = message.replace("expected ", "ожидалось ", 1)
        message = f"{message}; got {found} | {where}: {reason}, найдено {found}"
        raise Diagnostic("parser", self.token, message)
```

Проверка на готовом файле. Позиция — у токена }, на котором обнаружилась пропущенная точка с запятой.

```bash
bad=project/vendor/tvdsl/examples/step01/bad_missing_semicolon.funny
python3 -B project/funny.py check "$bad"
```

В конце будет «строка 3, позиция 1: ожидалось ';', найдено '}'». Для точного теста в project/tests/run_tests.py внутри test_t0_lexical_and_syntax_errors после self.check_errors(sources) вставь этот блок.

```python
        source = COURSE / "examples/step01/bad_missing_semicolon.funny"
        result = compiler("check", source)
        expected = "3:1: parser: expected ';'; got '}'"
        expected += " | строка 3, позиция 1: ожидалось ';', найдено '}'"
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr.strip(), f"{source}: {expected}")
```

**Запуск**

```bash
python3 -B project/tests/run_tests.py CompilerTests.test_t0_lexical_and_syntax_errors
```

<a id="card-4"></a>

### 4. Унарный минус

Код для проверки вставь в project/build/demo.funny.

```funny
main() returns r:int { r = -3 + 5; }
second() returns r:int { r = 1 - -2; }
```

Код парсера. В project/funny_syntax.py в Parser.prefix сразу после token = self.token находится нужная ветка. Если её убрали, вставь этот блок туда. В текущей версии он уже есть.

```python
        if self.accept("-"):
            if self.token.kind == "INT" and self.token.lexeme == "2147483648":
                self.take()
                return Expr(token, "int", -2147483648)
            return Expr(token, "unary", "-", (self.expression(7),))
```

Порог 7 выше приоритета умножения. Поэтому унарный минус берёт один аргумент, а бинарный минус остаётся в Parser.expression.

Проверка.

```bash
python3 -B project/funny.py ast "$p"
python3 -B project/funny.py run "$p"
python3 -B project/funny.py run "$p" --entry second
```

В AST виден unary со значением -, ответы 2 и 3.

<a id="card-5"></a>

### 5. Условие с not

Вставь в project/build/demo.funny.

```funny
main(a:int, b:int) returns r:int {
    if (not (a < b)) r = 1; else r = 0;
}
```

Место в проекте. В project/funny_syntax.py в Parser.prefix сразу после ветки унарного минуса находится этот уже реализованный блок. Если ветки нет в выданной копии, добавь его перед разбором "(".

```python
        if self.accept("not"):
            return Expr(token, "unary", "not", (self.expression(4),))
```

**Запуск**

```bash
python3 -B project/funny.py ast "$p"
python3 -B project/funny.py run "$p" --args 5 3
```

В AST виден unary not над сравнением <. JVM печатает 1. Для требования именно про interp замени содержимое $p на вариант ниже и запусти драйвер из раздела «Интерпретатор HW4».

```funny
function main(a:int, b:int) returns r:int {
    if (not (a < b)) { r = 1; } else { r = 0; }
}
```

**Запуск**

```bash
PYTHONPATH=HW4_IR python3 -B project/build/interp_demo.py "$p" main 5 3
PYTHONPATH=HW4_IR python3 -B project/build/interp_demo.py "$p" main 2 3
```

Ожидается 1, затем 0. В HW4_IR/interp.py в ASTMachine.eval унарная операция передаётся в ir.apply_unop, где для not возвращается not a.

<a id="card-6"></a>

### 6. Список ожидаемых токенов

Код для замены. В project/funny_syntax.py открой Parser.prefix. В конце метода, в ветке if token.kind == "IDENT" or self.at("length"), замени три строки от args = ... до expr = Expr(token, "call", token.lexeme, args) этим блоком.

```python
                args = () if self.at(")") else self.separated(self.expression)
                if not self.at(")"):
                    self.fail("expected ')' (or ',' for another argument)")
                self.expect(")")
                expr = Expr(token, "call", token.lexeme, args)
```

Проверка. Вставь намеренно сломанный пример в $p и запусти check.

```funny
main() returns r:int {
    r = f(1;
}
```

**Запуск**

```bash
python3 -B project/funny.py check "$p"
```

Ожидается 2:12: parser: expected ')' (or ',' for another argument); got ';'. Для мини-теста вставь этот элемент в кортеж sources в test_t0_lexical_and_syntax_errors файла project/tests/run_tests.py.

```python
            ("main() returns r:int {\n    r = f(1;\n}",
             "2:12: parser: expected ')' (or ',' for another argument); got ';'"),
```

В списке указаны только допустимые символы именно в аргументах вызова. Точка с запятой не закрывает скобку.

```bash
python3 -B project/tests/run_tests.py CompilerTests.test_t0_lexical_and_syntax_errors
```

## Семантический анализ

<a id="card-7"></a>

### 7. Предупреждение о неиспользуемой переменной

Файл project/funny_semantic.py. В импортах после заголовка модуля добавь import sys. В Checker.function сразу после self.slots = {} вставь три строки.

```python
        self.read_names = set()
        self.local_tokens = {b.name: b.token for b in function.locals}
        self.result_names = {b.name for b in function.results}
```

В Checker.infer в ветке kind == "name" перед return typ вставь строку. Вариант return bound[value] для связанного имени трогать не надо.

```python
            self.read_names.add(value)
```

В Checker.assignment внутри for target, typ in zip(stmt.targets, types) первым делом вставь две строки. Так попадут также локальные, появившиеся при первом присваивании.

```python
            if target.name not in self.result_names:
                self.local_tokens.setdefault(target.name, target.token)
```

В конце Checker.function сразу перед function.slot_types = self.slots вставь вывод.

```python
        for name, token in self.local_tokens.items():
            if name not in self.read_names:
                print(
                    f"{token.line}:{token.col}: warning: unused local {name!r}",
                    file=sys.stderr,
                )
```

Проверка. Вставь в $p и запусти.

```funny
main() returns r:int uses spare:int {
    spare = 1;
    r = 7;
}
```

**Запуск**

```bash
python3 -B project/funny.py run "$p"
```

Ожидается warning: unused local 'spare' в stderr, результат 7 в stdout и код выхода 0. Теперь поменяй r = 7; на r = spare;. Предупреждение исчезнет, а результат станет 1.

<a id="card-8"></a>

### 8. Имя в вызове оказалось переменной

Код для замены. В project/funny_semantic.py в Checker.infer найди ветку kind == "call". После function = self.functions.get(value) замени существующий if function is None.

```python
            if function is None:
                if value in self.slots or value in bound:
                    self.error(token, f"{value!r} is a variable, not a function")
                self.error(token, f"unknown function {value!r}")
```

Проверка. Вставь в $p.

```funny
main() returns r:int {
    x = 1;
    r = x(2);
}
```

**Запуск**

```bash
python3 -B project/funny.py check "$p"
```

Ожидается 3:9: semantic: 'x' is a variable, not a function. Если вместо x написать undeclared, сообщение должно остаться unknown function. В этой версии имена глобальных функций сохраняют прежнее разрешение.

<a id="card-9"></a>

### 9. Литерал вне диапазона int

Сейчас проверка срабатывает на парсере. Чтобы перенести её на семантику, в project/funny_syntax.py в Parser.prefix замени ветку if token.kind == "INT" целиком. Исключение для −2147483648 в ветке над ней оставь.

```python
        if token.kind == "INT":
            self.take()
            raw = token.lexeme
            value = int(raw) if len(raw) <= 10 else raw
            return Expr(token, "int", value)
```

В project/funny_semantic.py внутри Checker.infer замени ветку if kind == "int" целиком.

```python
        if kind == "int":
            if not isinstance(value, int) or not -(2**31) <= value <= 2**31 - 1:
                self.error(token, "integer literal out of int32 range")
            return INT
```

В project/tests/run_tests.py в сценарии с 2147483648 замени только parser: integer literal на semantic: integer literal. Файлы курса не редактируй.

Проверка. Сначала вставь в $p код ниже и запусти check.

```funny
main() returns r:int { r = 3000000000; }
```

**Запуск**

```bash
python3 -B project/funny.py check "$p"
```

Ожидается semantic: integer literal out of int32 range. Замени число на 2147483647 и запусти run. Должно вернуться 2147483647.

<a id="hw4-interp"></a>

## Интерпретатор HW4 для карточек 10–12 и 26

Текущий CLI project/funny.py исполняет программу на JVM. В нём нет команды interp. Для этих карточек используй существующий ASTMachine из HW4_IR в тренировочной копии. Он принимает синтаксис предыдущей лабы. В примерах ниже перед именем функции стоит function, а ветки и циклы оформлены блоками. Если на приёме задание относится только к финальному CLI, сначала обозначь эту разницу и покажи поведение через run.

Сохрани пробный драйвер в project/build/interp_demo.py. Он запускает интерпретатор через отдельный вход и передаёт флаг трассировки для карточки 12.

```python
import argparse
from pathlib import Path
from interp import ASTMachine, RunError
from parser import parse
from semantic import analyze

p = argparse.ArgumentParser()
p.add_argument("file", type=Path)
p.add_argument("entry")
p.add_argument("args", nargs="*", type=int)
p.add_argument("--trace", action="store_true")
cfg = p.parse_args()
tree, errors = parse(cfg.file.read_text(encoding="utf-8"))
if not errors:
    errors, _ = analyze(tree)
if errors:
    raise SystemExit("\n".join(map(str, errors)))
machine = ASTMachine(tree)
machine.trace_while = cfg.trace
try:
    print(machine.run(cfg.entry, cfg.args))
except RunError as error:
    raise SystemExit(error.kind)
```

Команда для пробных файлов этого раздела.

```bash
PYTHONPATH=HW4_IR python3 -B project/build/interp_demo.py "$p" main
```

<a id="card-10"></a>

### 10. Диагностика деления на ноль в interp

Место 1. В HW4_IR/interp.py в ASTMachine.call вставь строку сразу перед env = [scope]. Она хранит имя текущей функции.

```python
        scope['$func'] = name
```

Место 2. В том же файле в ASTMachine.eval, внутри ветки A.BinaryOp, после вычисления a и b вставь проверку перед return ir.apply_binop(e.op, a, b).

```python
            if e.op == "/" and b == 0:
                raise RunError(
                    f"division by zero, функция {env[0]['$func']}, строка {e.line}"
                )
```

Код для проверки вставь в $p. Используй драйвер из начала раздела.

```funny
function main() returns r:int {
    r = 1 / 0;
}
```

**Запуск**

```bash
rc=0
msg=$(PYTHONPATH=HW4_IR python3 -B project/build/interp_demo.py "$p" main 2>&1) || rc=$?
printf '%s\n' "$msg"
test "$rc" = 1 && test "$msg" = 'division by zero, функция main, строка 2'
```

Драйвер печатает сообщение без стектрейса. Здесь исправляется интерпретатор HW4. В JVM-версии проекта исключение по-прежнему формирует Java.

<a id="card-11"></a>

### 11. Встроенная abs(x) для interp

Место 1. В HW4_IR/semantic.py в SemanticAnalyzer.infer_call найди if e.name == 'length'. Сразу после блока для length и перед sym = self.symtab.lookup(e.name) вставь этот блок.

```python
        if e.name == 'abs':
            if len(arg_types) != 1:
                self.error("abs expects one argument", e.line, e.col)
            elif not compatible(INT, arg_types[0]):
                self.error("abs expects int", e.line, e.col)
            return INT
```

Место 2. В HW4_IR/interp.py в ASTMachine.eval внутри A.Call вставь ниже обработчика length и перед return self.call(e.name, args, depth + 1).

```python
            if e.name == 'abs':
                return ir.wrap32(abs(args[0]))
```

Проверка. Вставь в $p и запусти драйвер.

```funny
function main() returns r:int { r = abs(-5); }
```

**Запуск**

```bash
PYTHONPATH=HW4_IR python3 -B project/build/interp_demo.py "$p" main
```

Ожидается 5. Замени abs(-5) на abs(1, 2) и повтори запуск. Ожидается abs expects one argument. Для abs(true) ожидается abs expects int. В проектном CLI эти правки не меняют набор встроенных функций, потому что run использует JVM.

<a id="card-12"></a>

### 12. Трассировка while в interp

Код для замены. В HW4_IR/interp.py в ASTMachine.exec_stmt замени всю ветку elif isinstance(s, A.While) до следующего elif.

```python
        elif isinstance(s, A.While):
            while True:
                cond = self.eval(s.cond, env, depth)
                if getattr(self, "trace_while", False):
                    print(f"while {s.line}: {str(cond).lower()}")
                if not cond:
                    break
                self.tick()
                self.exec_block(s.body, env, depth)
```

Код для проверки. Перепиши $p в синтаксисе HW4. Это исполняемая часть sqrt, без проектных аннотаций. Флаг читает драйвер из начала раздела.

```funny
function main(n:int) returns x:int {
    x = 0;
    var y = 0;
    while (y <= n) { y = y + 2 * x + 1; x = x + 1; }
    x = x - 1;
}
```

**Запуск**

```bash
PYTHONPATH=HW4_IR python3 -B project/build/interp_demo.py "$p" main 17 --trace
```

Появятся пять строк while 4: true, одна while 4: false и ответ 4. Без --trace остаётся только 4. Условие вычисляется один раз на каждую проверку.

## Трёхадресный код

<a id="card-13"></a>

### 13. Нумерация меток с L0

Файл project/funny_tac.py. Замени метод Lowerer.label целиком.

```python
    def label(self):
        self.label_count += 1
        return f"L{self.label_count - 1}"
```

Проверка. Вставь в $p и посмотри TAC.

```funny
main(n:int) returns r:int {
    if (n > 0) r = 1; else r = 2;
}
```

**Запуск**

```bash
python3 -B project/funny.py tac "$p"
```

Ожидаются `L0` и `L1`. Один и тот же номер используется при создании метки и ссылке из `goto`. Чтобы добавить эталон именно для TAC, сохрани тот же пример в `project/tests/live_labels.funny` и создай дамп одной командой.

```bash
python3 -B project/funny.py tac project/tests/live_labels.funny > project/tests/expected/live_labels.tac
```

В `project/tests/run_tests.py` добавь этот метод в класс `CompilerTests` прямо перед `test_t1_semantic_errors`.

```python
    def test_t1_label_numbering(self):
        actual = self.assert_ok(compiler("tac", TESTS / "live_labels.funny"))
        expected = (EXPECTED / "live_labels.tac").read_text(encoding="utf-8")
        self.assertEqual(actual, expected)
```

```bash
python3 -B project/tests/run_tests.py CompilerTests.test_t1_label_numbering
```

<a id="card-14"></a>

### 14. Строки исходника у присваиваний в TAC

Место 1. В project/funny_tac.py в Lowerer.statements внутри for target, value найди self.emit(ir.Copy(self.slots[target.name], value)) и замени одну строку.

```python
                    instruction = ir.Copy(self.slots[target.name], value)
                    instruction.source_line = stmt.token.line
                    self.emit(instruction)
```

Место 2. В HW4_IR/ir.py замени fmt_body_line целиком. Старые инструкции без source_line сохраняют прежний формат.

```python
def fmt_body_line(i):
    body = fmt_instr(i) if isinstance(i, Label) else "  " + fmt_instr(i)
    line = getattr(i, "source_line", None)
    return body if line is None else body + f"  ; строка {line}"
```

Проверка.

```bash
python3 -B project/funny.py tac project/examples/sqrt.funny
```

У начальных присваиваний x = 0 и y = 0 должны быть строки 8 и 9, у двух присваиваний в while — 12 и 13. Номера берутся с узла Stmt, а не из позиции инструкции в дампе.

<a id="card-15"></a>

### 15. Статистика функции в конце TAC

Файл project/funny.py. В command замени целиком ветку if args.stage in ("tac", "opt") вместе с её return 0.

```python
    if args.stage == "tac":
        for func in program.functions:
            print(ir.function_to_text(func))
            instructions = func.instr_count()
            labels = sum(isinstance(ins, ir.Label) for ins in func.body)
            calls = sum(isinstance(ins, ir.Call) for ins in func.body)
            print(f"instructions={instructions}, labels={labels}, calls={calls}")
            print()
        return 0
    if args.stage == "opt":
        print(ir.program_to_text(program), end="")
        return 0
```

Проверка. Вставь код в $p. В дампе шесть инструкций без меток, две метки и ноль вызовов. Статистика показывается отдельно для каждой функции.

```funny
main(n:int) returns r:int {
    if (n > 0) r = 1; else r = 2;
}
```

**Запуск**

```bash
python3 -B project/funny.py tac "$p"
Ожидается instructions=6, labels=2, calls=0
```

## Управляющий граф

<a id="card-16"></a>

### 16. Удаление недостижимых блоков

Удаление недостижимых блоков уже применяется при `dce`. Для демонстрации добавь флаг `--reachable-only` и перестрой граф только из достижимых блоков. Достижимость уже вычисляет `cfg.build_cfg` обходом от входа в функцию.

Место 1. В project/funny.py в arguments внутри for stage сразу после sub.add_argument("source", type=Path) вставь код.

```python
        if stage == "cfg":
            sub.add_argument("--reachable-only", action="store_true")
```

Место 2. В `project/funny.py` в `command` замени весь блок `if args.stage == "cfg":` до его `return 0` включительно.

```python
    if args.stage == "cfg":
        graphs = []
        for func in program.functions:
            graph = cfg.build_cfg(func)
            if args.reachable_only:
                func.body = [ins for block in graph.reachable_blocks()
                             for ins in block.instrs]
                graph = cfg.build_cfg(func)
            graphs.append(graph)
        print(cfg.program_cfg_text(graphs), end="")
        return 0
```

Проверка. Вставь в $p. Сравни два графа.

```funny
main() returns r:int {
    if (true) r = 1; else r = 2;
}
```

**Запуск**

```bash
python3 -B project/funny.py cfg "$p" --opt const
python3 -B project/funny.py cfg "$p" --opt const --reachable-only
```

В обеих командах `--opt const` упрощает переход с постоянным условием. В первом выводе блок с `r = 2` помечен `[unreachable]`. Во втором остаются достижимые блоки, а повторный вызов `build_cfg` вычисляет их рёбра, предшественников и преемников по новому TAC.

<a id="card-17"></a>

### 17. Счётчик предшественников в cfg

Место 1. В HW4_IR/cfg.py замени строку def cfg_text(cfg): на строку ниже. Внутри for b in cfg.blocks: после tags = _tags(cfg, b) добавь display.

```python
def cfg_text(cfg, show_pred=False):
        display = f"{b.name} (pred={len(b.preds)})" if show_pred else b.name
```

В той же функции замени вызов lines.append, который содержит "preds:", на этот блок.

```python
        lines.append('  %s%s  preds: %s  succs: %s'
                     % (display, ' [%s]' % ', '.join(tags) if tags else '',
                        names(b.preds), succ))
```

Место 2. В HW4_IR/cfg.py замени program_cfg_text целиком.

```python
def program_cfg_text(cfgs, show_pred=False):
    return '\n\n'.join(cfg_text(c, show_pred=show_pred) for c in cfgs) + '\n'
```

Место 3. В project/funny.py в ветке if args.stage == "cfg" замени только строку print.

```python
        graphs = [cfg.build_cfg(func) for func in program.functions]
        print(cfg.program_cfg_text(graphs, show_pred=True), end="")
```

Проверка.

```bash
python3 -B project/funny.py cfg project/examples/sqrt.funny
```

У заголовка цикла две входящие дуги, от инициализации и из тела. В дампе ожидается B2 (pred=2). Значение берётся из уже вычисленного списка preds. Флаг по умолчанию выключен, поэтому старые дампы HW4 сохраняют свой формат.

<a id="card-18"></a>

### 18. Пометка обратных рёбер

Место 1. В HW4_IR/cfg.py замени сигнатуру cfg_text и строку succ = ... внутри for b in cfg.blocks. Для этой карточки начинай с чистой копии, до правки 17.

```python
def cfg_text(cfg, mark_back=False):
        succ = ', '.join(
            f"{cfg.blocks[s].name} ({kind})"
            + (" (back)" if mark_back and s < b.index else "")
            for s, kind in b.succs
        ) or '-'
```

Место 2. В HW4_IR/cfg.py замени program_cfg_text целиком.

```python
def program_cfg_text(cfgs, mark_back=False):
    return '\n\n'.join(cfg_text(c, mark_back=mark_back) for c in cfgs) + '\n'
```

Место 3. В project/funny.py в ветке cfg замени строку print.

```python
        graphs = [cfg.build_cfg(func) for func in program.functions]
        print(cfg.program_cfg_text(graphs, mark_back=True), end="")
```

Проверка.

```bash
python3 -B project/funny.py cfg project/examples/sqrt.funny
python3 -B project/funny.py cfg project/vendor/tvdsl/examples/step04/good_if_basic.funny
```

В sqrt одна пометка (back), у перехода из тела к заголовку. В abs с if без цикла пометок нет. Здесь применяется признак из задания s < b.index.

## Оптимизации

<a id="card-19"></a>

### 19. Свёртка вычитания констант

Код для проверки вставь в $p.

```funny
main() returns r:int { r = 7 - 3; }
```

Где править, если обработчик убран. В HW4_IR/opt.py в fold внутри try перед проверкой ir.UnOp должна стоять ветка для двух констант. В текущей версии она уже есть. Сохрани использование ir.apply_binop, чтобы не потерять 32-битную семантику.

```python
        if (isinstance(ins, BinOp) and isinstance(ins.left, Const)
                and isinstance(ins.right, Const)):
            value = ir.apply_binop(ins.op, ins.left.value, ins.right.value)
            return Copy(ins.dst, const_of(value, ins.dst.type))
```

В HW4_IR/ir.py в apply_binop перед случаем умножения должно быть вычитание. Текущий код уже содержит эту ветку.

```python
    if op == '-':
        return wrap32(a - b)
```

Проверка.

```bash
python3 -B project/funny.py tac "$p"
python3 -B project/funny.py opt "$p" --opt const
```

В сыром TAC есть 7 - 3, после const — r = 4. Замени выражение в $p на 1 / 0 и снова запусти opt. Деление остаётся, потому что fold перехватывает RunError.

<a id="card-20"></a>

### 20. Свёртка унарного минуса

Код для проверки вставь в $p.

```funny
main() returns r:int { r = -(2 + 3); }
```

Куда вставлять обработчик. В HW4_IR/opt.py в fold внутри try после обработки BinOp двух констант и перед Cond должна быть эта ветка. В текущем коде она уже реализована.

```python
        if (isinstance(ins, UnOp) and ins.op != 'length'
                and isinstance(ins.arg, Const)):
            value = ir.apply_unop(ins.op, ins.arg.value)
            return Copy(ins.dst, const_of(value, ins.dst.type))
```

В HW4_IR/ir.py в apply_unop сохрани обработку отрицания числа. Вставлять её надо перед веткой not, если она удалена.

```python
    if op == '-':
        return wrap32(-a)
```

Проверка.

```bash
python3 -B project/funny.py tac "$p"
python3 -B project/funny.py opt "$p" --opt const
python3 -B project/funny.py run "$p"
```

Сложение сворачивается до 5, унарный минус — до −5. В opt появится r = -5, на JVM результат −5.

<a id="card-21"></a>

### 21. Удаление мёртвой временной

Код для проверки вставь в $p.

```funny
main(n:int) returns r:int {
    unused = (n + 1) * 2;
    r = n;
}
```

Где проходит удаление. В HW4_IR/opt.py открой dce_once. После alive = set(live.live_out[b.index]) должен идти такой обратный обход. В текущем файле этот код уже есть. Если просят восстановить правку, замени цикл от for ins in reversed(b.instrs) до kept.append(ins).

```python
        for ins in reversed(b.instrs):
            ds = def_names(ins)
            if is_pure(ins) and ds and not (set(ds) & alive):
                continue
            alive = (alive - set(ds)) | set(use_names(ins))
            kept.append(ins)
```

Проверка.

```bash
python3 -B project/funny.py tac "$p"
python3 -B project/funny.py opt "$p" --opt dce
python3 -B project/funny.py run "$p" --opt none --args 4
python3 -B project/funny.py run "$p" --opt dce --args 4
```

В opt исчезают unused и обе арифметические операции, а оба запуска дают 4. Если заменить выражение на 1 / 0, деление остаётся как потенциальное исключение.

## Байткод и рантайм

<a id="card-22"></a>

### 22. Объяснение цикла из javap по инструкциям

Возьми готовый исходник project/examples/sqrt.funny как вход. Код компилятора в этой карточке менять не надо. Собери sqrt без оптимизаций. Открой в javap именно public static int main(int). Второй main принимает String[] и только запускает функцию. Кодогенератор переводит CFG в Java-диспетчер в Method.generate. Поэтому goto обычно возвращает к switch, а номер следующего блока лежит в локальном слоте pc.

```bash
python3 -B project/funny.py tac project/examples/sqrt.funny
python3 -B project/funny.py compile project/examples/sqrt.funny --opt none
javap -p -c -classpath project/build Sqrt
```

В проверенной сборке n лежит в слоте 0, x — 1, y — 2, pc — 9. Для первого участка покажи стек до и после. Слева в скобках дно стека, справа верх.

```text
66: iload_2       [] -> [y]
67: iload_0       [y] -> [y, n]
68: if_icmpgt     [y, n] -> []; прыжок при y > n
71: iconst_1      [] -> [1]; условие y <= n истинно
72: goto 76      [1] -> [1]
75: iconst_0     [] -> [0]; сюда прыгаем, если y > n
76: istore_3     [bool] -> []; сохраняется результат сравнения
```

После этого ветка выбирает номер 2 для тела или 3 для выхода. Для инкремента покажи iload_1, iconst_1, iadd. Стек меняется [] → [x] → [x, 1] → [x+1]. Далее istore сохраняет значение во временный слот, iload его загружает, istore_1 обновляет x. В конце тела pc получает 1 и goto возвращает к диспетчеру. Если номера инструкций в твоём javap отличаются, найди их по именам, а не по смещениям.

<a id="card-23"></a>

### 23. Второе значение в returns

Код до правки поставь в конец project/tests/runtime.funny. Имена livepair и livepairDemo новые, остальные функции не меняй.

```funny
livepair(n:int) returns x:int {
    x = n + 1;
}
livepairDemo(n:int) returns r:int {
    r = livepair(n);
}
```

**Запуск**

```bash
python3 -B project/funny.py run project/tests/runtime.funny --entry livepairDemo --args 8
```

Проверь, что ответ 9. Код после правки вставь вместо этих двух функций целиком.

```funny
livepair(n:int) returns x:int, y:int {
    x = n + 1;
    y = n - 1;
}
livepairDemo(n:int) returns r:int, s:int {
    r, s = livepair(n);
}
```

В project/tests/expected/jvm.json в массив "runtime", сразу после строки для alias, вставь локальный случай с запятой в конце.

```json
    ["livepairDemo", ["8"], "[9, 7]"],
```

Проверка.

```bash
python3 -B project/funny.py run project/tests/runtime.funny --entry livepairDemo --args 8
javap -p -c -s -classpath project/build Runtime
python3 -B project/tests/run_tests.py CompilerTests.test_final_jvm_cases
```

Ожидается [9, 7]. У livepair дескриптор (I)[I, внутри видны newarray int и две iastore. В livepairDemo после вызова массива читаются индексы 0 и 1 через iaload.

<a id="card-24"></a>

### 24. Как проверить iconst, bipush, sipush и ldc

Выбор инструкции в этом проекте уже делает javac. Генератор Java печатает числовой литерал, а не байткод вручную. Запиши следующий исходник целиком в project/build/demo.funny ($p). Отдельная функция на каждую границу позволяет найти нужную загрузку в javap.

```funny
c0() returns r:int { r = 0; }
c1() returns r:int { r = 1; }
c127() returns r:int { r = 127; }
c128() returns r:int { r = 128; }
c32767() returns r:int { r = 32767; }
c32768() returns r:int { r = 32768; }
```

**Запуск**

```bash
python3 -B project/funny.py compile "$p" --opt none
javap -p -c -classpath project/build Demo
```

В методах получишь `iconst_0`, `iconst_1`, `bipush 127`, `sipush 128`, `sipush 32767` и `ldc` с `int 32768`. JVM-загрузку литералов выбирает `javac`, а `project/funny_jvm.py` генерирует Java. Для проверки границ сразу после сборки выполни этот блок в терминале.

```bash
python3 -B - <<'PY'
import re
import subprocess

dump = subprocess.check_output(
    ["javap", "-p", "-c", "-classpath", "project/build", "Demo"], text=True
)
expected = {
    "c0": r"iconst_0\b", "c1": r"iconst_1\b",
    "c127": r"bipush\s+127\b", "c128": r"sipush\s+128\b",
    "c32767": r"sipush\s+32767\b", "c32768": r"ldc(?:_w)?\s+.*// int 32768\b",
}
for method, opcode in expected.items():
    body = dump.split(f"public static int {method}();", 1)[1].split("\n\n", 1)[0]
    assert re.search(r":\s+" + opcode, body), method
    print(f"{method}: OK")
PY
```

## Тесты и инфраструктура

<a id="card-25"></a>

### 25. Тест на необъявленную переменную

Файл project/tests/run_tests.py. Найди test_t1_semantic_errors и кортеж sources. После существующего сценария с missing вставь этот элемент перед закрывающей скобкой кортежа.

```python
            ("main() returns r:int {\n    r = absent + 1;\n}",
             "2:9: semantic: unknown variable 'absent'"),
```

Проверка.

```bash
python3 -B project/tests/run_tests.py CompilerTests.test_t1_semantic_errors
python3 -B project/tests/run_tests.py
```

Тест создаёт временный исходник из строки, запускает check, сверяет код 1 и диагностику. Если изменится номер столбца или исчезнет проверка неизвестного имени, сценарий упадёт. Место проверки в компиляторе — Checker.infer в ветке kind == "name".

<a id="card-26"></a>

### 26. Переполнение целого в interp и на JVM

Случай 2147483647 + 1 уже покрыт функцией wrap. Для отдельной живой правки добавь соседний случай, который тоже проверяет заворачивание через границу.

Место 1. В конец project/tests/runtime.funny добавь функцию.

```funny
wrapNext() returns r:int {
    r = 2147483647 + 2;
}
```

Место 2. В project/tests/expected/jvm.json в массив "runtime" вставь после строки wrap этот случай.

```json
    ["wrapNext", [], "-2147483647"],
```

Проверка на JVM.

```bash
python3 -B project/funny.py run project/tests/runtime.funny --entry wrap
python3 -B project/funny.py run project/tests/runtime.funny --entry wrapNext
```

Ожидаются `-2147483648` и `-2147483647`. Для проверки обоих случаев через интерпретатор помести в `$p` следующий исходник и запусти [драйвер HW4](#hw4-interp).

```funny
function main() returns r:int { r = 2147483647 + 1; }
function nextValue() returns r:int { r = 2147483647 + 2; }
```

**Запуск**

```bash
PYTHONPATH=HW4_IR python3 -B project/build/interp_demo.py "$p" main
PYTHONPATH=HW4_IR python3 -B project/build/interp_demo.py "$p" nextValue
python3 -B project/tests/run_tests.py CompilerTests.test_final_jvm_cases
```

Интерпретатор выдаст те же числа. В HW4 переполнение обрабатывает `wrap32`, JVM использует 32-битную арифметику `int`. `test_final_jvm_cases` проверяет оба примера на JVM с оптимизацией и без неё.

<a id="card-27"></a>

### 27. Регенерация локальных golden-файлов

Сделай project/tests/regen_golden.sh. Скрипт запускается из корня. Он сначала получает все три новых файла во временном каталоге и только после успеха заменяет локальные эталоны. Исходные материалы vendor/tvdsl, результаты JVM и диагностики в JSON не входят в регенерацию.

```bash
#!/usr/bin/env bash
set -eu
golden_tmp=$(mktemp -d)
trap 'rm -rf "$golden_tmp"' EXIT
for stage in tokens ast desugar; do
    python3 -B project/funny.py "$stage" project/tests/frontend.funny \
        > "$golden_tmp/frontend.$stage"
done
for stage in tokens ast desugar; do
    mv "$golden_tmp/frontend.$stage" "project/tests/expected/frontend.$stage"
done
```

В конец раздела «Тесты» в project/README.md в тренировочной копии вставь этот текст.

````markdown
Если изменился формат дампа, обновите локальные эталоны командой ниже.

```bash
bash project/tests/regen_golden.sh
```
````

Для демонстрации в `project/funny.py` измени `indent=2` на `indent=4` в `dump`. Первый запуск теста покажет расхождение, второй подтвердит обновление эталонов.

```bash
python3 -B project/tests/run_tests.py CompilerTests.test_t0_golden_dumps
bash project/tests/regen_golden.sh
python3 -B project/tests/run_tests.py CompilerTests.test_t0_golden_dumps
python3 -B project/tests/run_tests.py
```

## Верификация и Z3

В текущем проекте `requires`, `ensures` и `invariant` проверяются по типам и остаются в AST. Встроенной команды `vc` пока нет. В карточках 28–30 условия выписываются вручную в SMT-LIB, а затем проверяются внешним Z3. Формулы ниже используют математические целые. Чтобы связать результат с запуском на JVM, нужны входы, на которых вычисления укладываются в `int`.

```bash
command -v z3
```

<a id="card-28"></a>

### 28. Инвариант и проверки init, step, exit

Файл 1. Создай project/build/count-vc.funny и вставь целиком.

```funny
main(n:int) requires n >= 0 returns i:int ensures i == n {
    i = 0;
    while (i < n)
    invariant 0 <= i and i <= n
    { i = i + 1; }
}
```

**Запуск**

```bash
python3 -B project/funny.py ast project/build/count-vc.funny
```

Файл 2. В project/build/count-vc.smt2 вставь только SMT-код ниже. Каждый запрос ищет нарушение одного обязательства.

```smt2
(set-logic QF_LIA)
(declare-const n Int)
(declare-const i Int)
(define-fun inv ((k Int)) Bool (and (<= 0 k) (<= k n)))
(assert (>= n 0))
(push)
(assert (not (inv 0)))
(check-sat)
(pop)
(push)
(assert (and (inv i) (< i n) (not (inv (+ i 1)))))
(check-sat)
(pop)
(push)
(assert (and (inv i) (>= i n) (not (= i n))))
(check-sat)
(pop)
```

После сохранения файла выполни в терминале команду ниже.

```bash
z3 project/build/count-vc.smt2
```

В проверке получаются три unsat. Сначала проверяется i = 0, затем один шаг из инварианта и условия, в конце равенство i = n следует из i ≤ n и i ≥ n. Для завершения можно объяснить вариант n − i, который положителен при входе в тело и уменьшается на один.

<a id="card-29"></a>

### 29. Как ensures меняет проверку выхода sqrt

Файл 1. Скопируй project/examples/sqrt.funny в $p.

```bash
cp project/examples/sqrt.funny "$p"
```

Замени одну строку invariant на строку ниже. Для первого прогона замени строку ensures на ensures true.

```funny
    invariant 0 <= x and y == x * x and minus(x, 1, n)
ensures true
```

В обоих вариантах можно увидеть ensures командой python3 -B project/funny.py ast "$p". Для второго прогона верни точное постусловие.

```funny
ensures x * x <= n and (x + 1) * (x + 1) > n
```

Добавленное условие инварианта 0 <= x одинаково во всех прогонах. Это условие устанавливается при x = 0 и сохраняется при x = x + 1. Затем верни постусловие из памятки. Проверки init и step останутся теми же, а выходное обязательство станет содержательным. Оно учитывает последнее x = x - 1.

В project/build/sqrt-exit.smt2 можно записать проверку именно выхода. Здесь x — значение до последнего присваивания, r — то, что вернётся.

```smt2
(set-logic QF_NIA)
(declare-const n Int)
(declare-const x Int)
(define-fun sq ((k Int)) Int (* k k))
(define-fun r () Int (- x 1))
(assert (and (>= n 0) (>= x 0) (> (sq x) n)))
(assert (=> (>= x 1) (<= (sq r) n)))
(push)
(assert (not true))
(check-sat)
(pop)
(assert (not (and (<= (sq r) n) (> (sq (+ r 1)) n))))
(check-sat)
```

После сохранения запусти решатель.

```bash
z3 project/build/sqrt-exit.smt2
```

Для обоих запросов получается unsat. Первый проверяет тривиальную цель, второй — квадрат результата и квадрат следующего числа. Условие sq(x) > n следует из выхода при y = sq(x). Ограничение для sq(r) берётся из minus(x, 1, n). Укажи, что это две проверки выхода, а не полный автоматический вывод VC.

<a id="card-30"></a>

### 30. Сломанный инвариант и контрпример

Файл 1. Создай project/build/bad-invariant.funny и вставь программу.

```funny
main(n:int) requires n == 4 returns r:int {
    r = 0;
    while ((r + 1) * (r + 1) <= n)
    invariant 0 <= r and r * r < n
    { r = r + 1; }
}
```

После шага от r = 1 к r = 2 условие 4 < 4 ложно, хотя условие цикла разрешило шаг. Файл 2. В project/build/bad-step.smt2 вставь проверку этого перехода.

```smt2
(set-logic QF_NIA)
(declare-const r Int)
(define-fun sq ((k Int)) Int (* k k))
(assert (and (>= r 0) (< (sq r) 4) (<= (sq (+ r 1)) 4)))
(assert (not (< (sq (+ r 1)) 4)))
(check-sat)
(get-value (r))
```

После сохранения запусти решатель.

```bash
z3 project/build/bad-step.smt2
```

Получается sat и r = 1. Объясни, что модель показывает старое состояние. После тела r будет 2, и нарушение относится к строгому инварианту. Затем в bad-invariant.funny замени r * r < n на r * r <= n. В bad-step.smt2 замени две строки assert на приведённые ниже и удали строку get-value.

```smt2
(assert (and (>= r 0) (<= (sq r) 4) (<= (sq (+ r 1)) 4)))
(assert (not (<= (sq (+ r 1)) 4)))
```

Строку (check-sat) оставь после двух assert. Повтори команду. Результат меняется на unsat. Условие цикла разрешает следующий квадрат, равный n, поэтому правка нужна именно в инварианте.
