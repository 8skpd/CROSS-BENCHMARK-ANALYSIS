# Кросс-бенчмарк нормализация производительности процессоров

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Results](https://img.shields.io/badge/results-23%20CPUs-green.svg)](results/merged_data.csv)

Автоматизированный анализ методов нормализации данных производительности процессоров из различных бенчмарков (UserBenchmark, PassMark).

## Ключевые результаты

| Метод | MAE | MAPE | Pearson | Spearman |
|-------|-----|------|---------|----------|
| **Log** | **0.034** | **4.20%** | 0.921 | 0.959 |
| Rank | 0.064 | 20.94% | 0.959 | 0.959 |
| Min-Max | 0.170 | 61.32% | 0.895 | 0.959 |
| Raw | 4583.67 | 98.39% | 0.895 | 0.959 |

**Вывод**: Метод логарифмического масштабирования (Log) показал наилучшую точность кросс-бенчмарк перевода с сокращением ошибки на **99.9%** по сравнению с сырыми данными.

## Быстрый старт

```bash
# 1. Клонирование репозитория
git clone https://github.com/8skpd/CROSS-BENCHMARK-ANALYSIS.git

# 2. Загрузка данных и расчёт метрик
python main.py --synthetic

# 3. Генерация графиков
python main.py

```


## Визуализации

Проект автоматически генерирует 6 графиков:

| Файл | Описание |
|------|----------|
| `fig1_scatter_raw.png` | Корреляция сырых баллов UserBenchmark vs PassMark |
| `fig2_distribution.png` | Распределение баллов (4 подграфика) |
| `fig3_methods_mae.png` | Сравнение методов по MAE |
| `fig4_methods_rmse.png` | Сравнение методов по RMSE |
| `fig5_methods_pearson.png` | Сравнение по корреляции Пирсона |
| `fig6_methods_spearman.png` | Сравнение по корреляции Спирмена |

## Требования

- Python 3.10+
- pandas
- numpy
- matplotlib
- seaborn
- scipy
- scikit-learn

Установка:
```bash
pip install pandas numpy matplotlib seaborn scipy scikit-learn
```

## Использование

### Режим 1: Реальные данные
```bash
python main.py
```
Загружает данные с UserBenchmark и PassMark (требуется интернет).

### Режим 2: Синтетические данные (для тестов)
```bash
python main.py --synthetic
```
Генерирует реалистичные синтетические данные для демонстрации методики.


Создаёт все визуализации в `results/figures/`.

## Ссылки

- [UserBenchmark](https://www.userbenchmark.com/)
- [PassMark](https://www.passmark.com/)

---
