# Компилятор Funny для JVM

Компилятор принимает исходник `.funny` и создаёт `.class` для JVM 8 и новее. Стадии компиляции доступны отдельными командами. Лексер использует генератор автомата из HW4, а трёхадресный код, CFG и оптимизации используют структуры и проходы из `HW4_IR`.

## Сборка и запуск

Нужны Python 3.10+ и JDK 11+ с командами `javac`, `java` и `javap` в PATH. Собранные классы запускаются на JVM 8+. Команды ниже выполняются из общего корня, где рядом находятся папки `project` и `HW4_IR`. Сторонние Python-пакеты не нужны.

```bash
python3 -B project/funny.py compile project/examples/sqrt.funny -o project/build
java -cp "project/build:project/build/funny-runtime.jar" Sqrt 81
```

Результат — `9`. Вместе с `Sqrt.class` появляется `funny-runtime.jar` и сгенерированный `Sqrt.java`. В Windows в аргументе `-cp` используется разделитель `;`. Команда `run` сама собирает класс, задаёт classpath и передаёт аргументы JVM-программе.

```bash
python3 -B project/funny.py run project/examples/sqrt.funny --args 81
python3 -B project/funny.py run project/examples/reverse.funny --args '[1,2,3,4,5]' 5
python3 -B project/funny.py run project/examples/tuples.funny --args -17 5
```

Массив передаётся одним аргументом в квадратных скобках. По умолчанию вызывается функция Funny `main`, а при её отсутствии — первая функция файла. Другую функцию можно выбрать флагом `--entry ИМЯ` до `--args`. Сборка и запуск по умолчанию используют оптимизации `const,dce`. Флаг `--opt none` отключает их.

Для массивов используется оригинальный `funny-runtime.jar`. Локальные и возвращаемые массивы начинают пустыми. Запись по неотрицательному индексу при необходимости расширяет копию и заполняет пропуски нулями. Например, официальный `growarray.funny` возвращает `[42, 0, 0, 17]`. [Рантайм и исходные примеры курса](vendor/tvdsl/UPSTREAM.md)

## Сквозная демонстрация

```bash
python3 -B project/funny.py tokens project/examples/sqrt.funny
python3 -B project/funny.py ast project/examples/sqrt.funny
python3 -B project/funny.py tac project/examples/sqrt.funny
python3 -B project/funny.py cfg project/examples/sqrt.funny
python3 -B project/funny.py opt project/examples/sqrt.funny
python3 -B project/funny.py compile project/examples/sqrt.funny
python3 -B project/funny.py run project/examples/sqrt.funny --args 81
javap -c -classpath "project/build:project/build/funny-runtime.jar" Sqrt
```

Команда `desugar` показывает AST до проверки типов. На `project/examples/reverse.funny` видно преобразование `m[i] = v` в присваивание `m = update(m, i, v)`. Команда `check` запускает лексер, парсер и семантический анализ. Для демонстрации ошибки можно временно сделать правку в копии примера, например присвоить `n = 0` в теле `main` из `sqrt.funny`. Компилятор укажет позицию записи в параметр.

## Тесты

```bash
python3 -B project/tests/run_tests.py
```

Дампы токенов, AST и обессахаривания сверяются с файлами в `tests/expected`. Негативные тесты проверяют позиции и причины ошибок. Позитивные программы и случаи с исключениями собираются с оптимизацией и без неё, затем запускаются на JVM. Отдельно проверяются версия байт-кода Java 8, дескриптор массива `LImmutableIntArray;`, многозначный возврат `(II)[I` и неизменность официального JAR.

Тесты охватывают все 45 примеров из публичного каталога `project/examples`. Для 25 программ сверяется запуск на JVM, для 20 файлов — диагностика. В двух случаях приоритет у памятки.

- `step05/good_while_nested.funny` сохраняется как поставлен. Запись в параметр `n` вызывает ошибку семантики согласно требованию памятки.
- В `step14/reverse.funny` второй квантор с именем `j` вложен в область первого. Оригинал сохраняется как пример диагностики, а сквозной запуск использует [версию reverse из памятки](examples/reverse.funny), где кванторы разделены.

## Отчёты и исходники

- [Отчёт T0](docs/report-t0.md) — токены, парсер, AST и обессахаривание.
- [Отчёт T1](docs/report-t1.md) — семантика, IR, CFG и кодогенерация.
- [Финальный отчёт](docs/report-final.md) — JVM, массивы, многозначный возврат, тесты и ограничения.
- [Парсер](funny_syntax.py), [семантика](funny_semantic.py), [TAC](funny_tac.py), [кодогенерация](funny_jvm.py) и [официальный рантайм](vendor/tvdsl/runtime/funny-runtime.jar).

При расхождениях используется предоставленная памятка. Синтаксис и ABI в остальных случаях сверены с [описанием языка Funny](https://github.com/nsu-fit/TVDSL/blob/7046442106e743501a2f39fcc5283ed6493173c7/funny.ru.md) и [спецификацией проекта](https://github.com/nsu-fit/TVDSL/blob/7046442106e743501a2f39fcc5283ed6493173c7/project/project_spec.md). Для формальной сдачи состояние проекта фиксируется тегом или ссылкой на коммит в учебном репозитории.
