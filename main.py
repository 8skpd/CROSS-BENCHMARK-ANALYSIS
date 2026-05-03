#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=============================================================================
КРОСС-БЕНЧМАРК АНАЛИЗ: ПОЛНЫЙ АВТОМАТИЧЕСКИЙ СКРИПТ
Объединяет загрузку данных, расчёт метрик и генерацию графиков

Что делает:
  1. Загружает данные с UserBenchmark и PassMark (или синтетические)
  2. Обрабатывает и сопоставляет модели между источниками
  3. Сохраняет merged_data.csv
  4. Рассчитывает метрики для всех методов нормализации
  5. Сохраняет normalization_results.csv
  6. Генерирует все графики для статьи
  7. Создаёт отчёты (LaTeX таблица, Markdown)

Запуск:
  python complete_analysis.py              # Реальные данные
  python complete_analysis.py --synthetic  # Синтетические данные

Выходные файлы в results/:
  - merged_data.csv              # Объединённые данные
  - normalization_results.csv    # Таблица метрик
  - results_table.tex            # LaTeX таблица
  - report.md                    # Markdown отчёт
  - figures/fig*.png             # Графики для статьи
=============================================================================
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
import requests
import time
import re
import sys
import argparse
from pathlib import Path
from datetime import datetime
from io import StringIO
import warnings

warnings.filterwarnings('ignore')


# КОНФИГУРАЦИЯ

class Config:
    URLS = {
        'userbenchmark': 'https://www.userbenchmark.com/resources/download/csv/CPU_UserBenchmarks.csv',
        'passmark_sample': 'https://www.passmark.com/downloads/DetailedBenchmarks_sample.csv'
    }
    CACHE_DIR = Path('data/cache')
    OUTPUT_DIR = Path('results')
    FIGURES_DIR = Path('results/figures')
    TIMEOUT = 15
    CACHE_MAX_AGE_HOURS = 24
    MIN_SAMPLES_UB = 50
    UB_COL = 'Benchmark'
    PM_COL = 'Benchmark_pm'
    METHODS = ['Raw', 'Min-Max', 'Z-score', 'Robust', 'Rank', 'Log', 'Reference']

    @classmethod
    def setup(cls):
        cls.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cls.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        cls.FIGURES_DIR.mkdir(parents=True, exist_ok=True)


# Настройки визуализации
plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams.update({
    'font.size': 11, 'axes.titlesize': 13, 'axes.labelsize': 11,
    'xtick.labelsize': 10, 'ytick.labelsize': 10, 'legend.fontsize': 9,
    'figure.titlesize': 14, 'figure.figsize': (10, 7),
    'savefig.dpi': 300, 'savefig.bbox': 'tight', 'savefig.format': 'png',
    'axes.linewidth': 1.2, 'grid.linewidth': 0.5, 'grid.alpha': 0.3,
})

COLORS = {
    'primary': '#2E86AB', 'secondary': '#A23B72', 'success': '#06A77D',
    'warning': '#F18F01', 'danger': '#C73E1D',
    'methods': ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2']
}


# ЧАСТЬ 1: ЗАГРУЗКА ДАННЫХ


def load_with_cache(url, cache_file, timeout=15, max_age_hours=24):
    """Загрузка CSV с кэшированием"""
    cache_path = Path(cache_file)
    if cache_path.exists():
        age = (time.time() - cache_path.stat().st_mtime) / 3600
        if age < max_age_hours:
            print(f"  ✓ Кэш ({age:.1f}ч): {cache_file.name}")
            try:
                return pd.read_csv(cache_path, low_memory=False)
            except:
                pass

    headers = {'User-Agent': 'Mozilla/5.0 Chrome/120.0.0.0 Safari/537.36', 'Accept': 'text/csv,*/*;q=0.9'}
    print(f"  🌐 Загрузка: {url.split('/')[-1]}...")
    try:
        response = requests.get(url, headers=headers, timeout=timeout)
        if response.status_code == 403:
            print(f"  ⚠ 403 Forbidden")
            return None
        response.raise_for_status()
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with open(cache_path, 'w', encoding='utf-8') as f:
            f.write(response.text)
        df = pd.read_csv(StringIO(response.text), low_memory=False)
        print(f"  ✓ Загружено {len(df):,} строк")
        return df
    except Exception as e:
        print(f"  ✗ Ошибка: {e}")
        return None


def generate_synthetic_ub(n=300):
    """Синтетические данные UserBenchmark"""
    np.random.seed(42)
    brands = ['Intel', 'AMD']
    base_models = ['Core i3', 'Core i5', 'Core i7', 'Core i9', 'Ryzen 3', 'Ryzen 5', 'Ryzen 7', 'Ryzen 9']
    data = []
    for i in range(n):
        brand = np.random.choice(brands)
        base = np.random.choice(base_models)
        suffix = np.random.choice(['', 'F', 'K', 'KF', 'X'], p=[0.5, 0.1, 0.1, 0.1, 0.2])
        model = f'{base}-{np.random.randint(1000, 9999)}{suffix}'
        ub_score = max(10, np.random.lognormal(6.5, 1.2))
        data.append({
            'Type': 'CPU', 'Part_Number': f'BOX-{i:06d}', 'Brand': brand,
            'Model': model, 'Rank': i + 1, 'Benchmark': round(ub_score, 1),
            'Samples': np.random.randint(50, 2000), 'URL': f'https://example.com/{i}',
        })
    print(f"  ✓ Сгенерировано {n} записей UserBenchmark")
    return pd.DataFrame(data)


def generate_synthetic_pm(n=30):
    """Синтетические данные PassMark"""
    np.random.seed(43)
    models = ['Intel Core i7-2600', 'AMD Phenom II X2 B55', 'Intel Core i9-14900KS',
              'AMD Ryzen 7 5800X', 'Intel Core i5-13600K', 'AMD Ryzen 9 7950X']
    data = []
    for i in range(n):
        model = np.random.choice(models) + (f' #{i}' if i >= len(models) else '')
        cpu_mark = max(500, np.random.lognormal(9.0, 1.2))
        data.append({
            'CPU name': model, 'CPU Mark': round(cpu_mark, 1),
            'Num CPUs': np.random.choice([1, 2, 4, 6, 8], p=[0.4, 0.25, 0.15, 0.1, 0.1]),
            'CPU Speed': round(np.random.uniform(2.0, 5.5), 2),
        })
    print(f"  ✓ Сгенерировано {n} записей PassMark")
    return pd.DataFrame(data)


# ЧАСТЬ 2: ОБРАБОТКА ДАННЫХ

def clean_model_name(name):
    """Очистка названия модели"""
    if pd.isna(name):
        return ""
    name = str(name).lower().strip()
    name = re.sub(r'\s*@\s*[\d.]+\s*ghz?', '', name)
    name = re.sub(r'[™®©®\(\)\[\]{}\'\"]', '', name)
    name = re.sub(r'\s+', '-', name)
    name = re.sub(r'-+', '-', name)
    return name.strip('-')


def process_ub(df, min_samples=50):
    """Обработка UserBenchmark"""
    print(f"\n📋 Обработка UserBenchmark...")
    if df.empty:
        print("  ✗ Пустой DataFrame")
        return pd.DataFrame()

    if len(df.columns) >= 2 and df.columns[0] == 'Type' and df.columns[1] == 'Type':
        df.columns = ['Type', 'Part_Number', 'Brand', 'Model', 'Rank', 'Benchmark', 'Samples', 'URL']
        print("  ✓ Исправлен дубликат колонок")

    if 'Samples' in df.columns:
        original = len(df)
        df = df[df['Samples'] >= min_samples].copy()
        print(f"  ✓ Фильтрация: {original} → {len(df)} записей")

    for col in ['Brand', 'Model', 'Part_Number']:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()

    df['model_clean'] = df['Model'].apply(clean_model_name)
    df['model_key'] = df['Brand'].str.lower().str.strip() + '-' + df['model_clean']
    df['model_key'] = df['model_key'].str.replace('--', '-', regex=False).str.strip('-')

    print(f"  🔍 Примеры model_key: {df['model_key'].head(3).tolist()}")

    if 'Benchmark' in df.columns:
        df['Benchmark'] = pd.to_numeric(df['Benchmark'], errors='coerce')
        df = df[df['Benchmark'].notna()].copy()

    df['source'] = 'UserBenchmark'
    print(f"  ✓ Готово: {len(df)} записей")
    return df


def process_pm(df):
    """Обработка PassMark"""
    print(f"\n📋 Обработка PassMark...")
    if df.empty:
        print("  ✗ Пустой DataFrame")
        return pd.DataFrame()

    print(f"  Исходные колонки: {df.columns.tolist()}")
    df.columns = df.columns.str.strip()

    model_col = None
    for candidate in ['CPU name', 'CPU Name', 'Processor Name', 'Name', 'Model']:
        if candidate in df.columns:
            model_col = candidate
            break
    if model_col and model_col != 'Model':
        df['Model'] = df[model_col]
        print(f"  ✓ Переименовано '{model_col}' → 'Model'")

    benchmark_col = None
    for candidate in ['CPU Mark', 'Cpu Mark', 'Mark', 'Score', 'Benchmark']:
        if candidate in df.columns:
            benchmark_col = candidate
            break
    if benchmark_col and benchmark_col != 'Benchmark':
        df['Benchmark'] = df[benchmark_col]
        print(f"  ✓ Переименовано '{benchmark_col}' → 'Benchmark'")

    if 'Brand' not in df.columns:
        def extract_brand(name):
            n = str(name).lower()
            if 'intel' in n or 'xeon' in n or 'core' in n:
                return 'Intel'
            elif 'amd' in n or 'ryzen' in n or 'phenom' in n:
                return 'AMD'
            return 'Unknown'

        df['Brand'] = df['Model'].apply(extract_brand)
        print(f"  ✓ Извлечён Brand из Model")

    df['model_clean'] = df['Model'].apply(clean_model_name)
    df['model_key'] = df['Brand'].str.lower().str.strip() + '-' + df['model_clean']
    df['model_key'] = df['model_key'].str.replace('--', '-', regex=False).str.strip('-')

    print(f"  🔍 Примеры model_key: {df['model_key'].head(3).tolist()}")

    if 'Benchmark' in df.columns:
        df['Benchmark'] = pd.to_numeric(df['Benchmark'], errors='coerce')
        df = df[df['Benchmark'].notna()].copy()

    df['source'] = 'PassMark'
    print(f"  ✓ Готово: {len(df)} записей")
    return df


def find_common_models(df_ub, df_pm):
    """Сопоставление моделей"""
    print(f"\n🔗 Сопоставление моделей...")
    print(f"  • UserBenchmark: {len(df_ub)} записей")
    print(f"  • PassMark: {len(df_pm)} записей")

    if 'model_key' not in df_ub.columns or 'model_key' not in df_pm.columns:
        print(f"  ✗ ОШИБКА: нет model_key!")
        return pd.DataFrame()

    df_ub = df_ub[df_ub['model_key'].notna() & (df_ub['model_key'] != '')].copy()
    df_pm = df_pm[df_pm['model_key'].notna() & (df_pm['model_key'] != '')].copy()

    ub_other_cols = [c for c in ['Model', 'Brand', 'Benchmark', 'Samples', 'Rank', 'URL'] if c in df_ub.columns]
    pm_other_cols = [c for c in ['Model', 'Benchmark', 'Brand', 'Cores', 'Frequency'] if c in df_pm.columns]

    merged = pd.merge(
        df_ub[['model_key'] + ub_other_cols],
        df_pm[['model_key'] + pm_other_cols].add_suffix('_pm'),
        left_on='model_key',
        right_on='model_key_pm',
        how='inner'
    )

    print(f"  ✓ Найдено {len(merged)} общих моделей")

    if len(merged) < 3 and len(df_ub) > 10 and len(df_pm) > 10:
        print(f"  🔍 Пробуем частичное сопоставление...")
        matches = []
        for _, ub in df_ub.iterrows():
            for _, pm in df_pm.iterrows():
                ub_k = str(ub.get('model_clean', ub.get('model_key', ''))).lower()
                pm_k = str(pm.get('model_clean', pm.get('model_key', ''))).lower()
                ub_b = str(ub.get('Brand', '')).lower()
                pm_b = str(pm.get('Brand', '')).lower()
                if ((ub_k in pm_k or pm_k in ub_k) and (ub_b == pm_b or 'unknown' in [ub_b, pm_b])):
                    matches.append({**ub.to_dict(), **{f'{k}_pm': v for k, v in pm.items()}})
        if matches:
            partial = pd.DataFrame(matches)
            print(f"  ✓ +{len(partial)} частичных совпадений")
            merged = pd.concat([merged, partial], ignore_index=True)

    print(f"  ✅ Итого: {len(merged)} моделей")
    return merged


# =============================================================================
# ЧАСТЬ 3: НОРМАЛИЗАЦИЯ И МЕТРИКИ
# =============================================================================

def normalize(method, series):
    """Применяет метод нормализации"""
    s = series.dropna()
    if len(s) < 2:
        return pd.Series(np.nan, index=series.index)

    if method == 'Raw':
        return series
    elif method == 'Min-Max':
        mn, mx = s.min(), s.max()
        return (series - mn) / (mx - mn) if mx != mn else pd.Series(0.5, index=series.index)
    elif method == 'Z-score':
        m, std = s.mean(), s.std()
        return (series - m) / std if std != 0 else pd.Series(0, index=series.index)
    elif method == 'Robust':
        med, q1, q3 = s.median(), s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        return (series - med) / iqr if iqr != 0 else pd.Series(0, index=series.index)
    elif method == 'Rank':
        return series.rank(method='average') / len(s)
    elif method == 'Log':
        eps = 1e-6
        shifted = series + eps
        mx = shifted.max()
        return np.log(shifted) / np.log(mx) if mx > 0 else pd.Series(0, index=series.index)
    elif method == 'Reference':
        ref = s.median()
        return series / ref if ref != 0 else pd.Series(1, index=series.index)
    return series


def calc_metrics(y1, y2):
    """Рассчитывает все метрики сравнения"""
    mask = y1.notna() & y2.notna()
    if mask.sum() < 2:
        return {'MAE': np.nan, 'RMSE': np.nan, 'MAPE': np.nan, 'Pearson': np.nan, 'Spearman': np.nan, 'n_samples': 0}

    a, b = y1[mask], y2[mask]
    mae = float(np.mean(np.abs(a - b)))
    rmse = float(np.sqrt(np.mean((a - b) ** 2)))
    nonzero = b != 0
    mape = float(np.mean(np.abs((a[nonzero] - b[nonzero]) / b[nonzero])) * 100) if nonzero.any() else np.nan
    pearson, _ = stats.pearsonr(a, b)
    spearman, _ = stats.spearmanr(a, b)

    return {'MAE': mae, 'RMSE': rmse, 'MAPE': mape, 'Pearson': float(pearson), 'Spearman': float(spearman),
            'n_samples': int(len(a))}


def calculate_all_metrics(df):
    """Рассчитывает метрики для всех методов"""
    print("\n" + "=" * 70)
    print("ШАГ 2: РАСЧЁТ МЕТРИК НОРМАЛИЗАЦИИ")
    print("=" * 70)

    if Config.UB_COL not in df.columns or Config.PM_COL not in df.columns:
        print(f"❌ Ошибка: не найдены колонки '{Config.UB_COL}' и '{Config.PM_COL}'")
        return None

    print(f"\n📊 Данные для анализа:")
    print(
        f"  • {Config.UB_COL}: {df[Config.UB_COL].notna().sum()} значений [{df[Config.UB_COL].min():.1f}, {df[Config.UB_COL].max():.1f}]")
    print(
        f"  • {Config.PM_COL}: {df[Config.PM_COL].notna().sum()} значений [{df[Config.PM_COL].min():.1f}, {df[Config.PM_COL].max():.1f}]")

    print(f"\n🔬 Оценка методов...")
    results = []
    for method in Config.METHODS:
        print(f"  🔹 {method:12s}...", end=" ")
        try:
            ub_norm = normalize(method, df[Config.UB_COL])
            pm_norm = normalize(method, df[Config.PM_COL])
            metrics = calc_metrics(ub_norm, pm_norm)
            metrics['Method'] = method
            results.append(metrics)
            print(f"MAE={metrics['MAE']:.4f}, Pearson={metrics['Pearson']:.4f}")
        except Exception as e:
            print(f"ошибка: {e}")

    if not results:
        print("\n❌ Не удалось рассчитать ни одну метрику!")
        return None

    results_df = pd.DataFrame(results)
    results_df.to_csv(Config.OUTPUT_DIR / 'normalization_results.csv', index=False, float_format='%.6f')
    print(f"\n✅ Сохранено: {Config.OUTPUT_DIR / 'normalization_results.csv'}")
    print(f"\n📊 Таблица результатов:")
    pd.set_option('display.precision', 4)
    print(results_df[['Method', 'MAE', 'RMSE', 'MAPE', 'Pearson', 'Spearman']].to_string(index=False))
    return results_df


# =============================================================================
# ЧАСТЬ 4: ВИЗУАЛИЗАЦИЯ
# =============================================================================

def save_figure(fig, filename):
    """Сохраняет график"""
    Config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    filepath = Config.FIGURES_DIR / filename
    fig.savefig(filepath, dpi=300, bbox_inches='tight', facecolor='white')
    plt.close(fig)
    print(f"  ✓ {filename}")


def plot_scatter_raw(df):
    """Fig 1: Scatter plot"""
    print("\n📈 График 1: Scatter plot...")
    mask = df[Config.UB_COL].notna() & df[Config.PM_COL].notna()
    if mask.sum() < 2:
        print("  ⚠ Недостаточно данных")
        return

    x, y = df.loc[mask, Config.UB_COL], df.loc[mask, Config.PM_COL]
    pearson, _ = stats.pearsonr(x, y)
    spearman, _ = stats.spearmanr(x, y)

    fig, ax = plt.subplots(figsize=(10, 7))
    ax.scatter(x, y, c=COLORS['primary'], alpha=0.7, edgecolors='black', linewidth=0.5, s=60)
    z = np.polyfit(x, y, 1)
    p = np.poly1d(z)
    ax.plot(x, p(x), "r--", linewidth=2, label=f'Регрессия: y={z[0]:.1f}x+{z[1]:.0f}')
    ax.set_xlabel('UserBenchmark Score', fontsize=11, fontweight='bold')
    ax.set_ylabel('PassMark CPU Mark', fontsize=11, fontweight='bold')
    ax.set_title('Корреляция бенчмарков', fontsize=13, fontweight='bold', pad=20)
    stats_text = f'Pearson: r={pearson:.3f}\nSpearman: ρ={spearman:.3f}\nn={len(x)}\nUB: [{x.min():.1f}, {x.max():.1f}]\nPM: [{y.min():.0f}, {y.max():.0f}]'
    ax.text(0.02, 0.98, stats_text, transform=ax.transAxes, fontsize=9, verticalalignment='top',
            bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
    ax.legend(fontsize=9, loc='upper left')
    ax.grid(True, alpha=0.3)
    save_figure(fig, 'fig1_scatter_raw.png')


def plot_distribution(df):
    """Fig 2: Распределение баллов"""
    print("\n📈 График 2: Распределение...")
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    ub_data = df[Config.UB_COL].dropna()
    pm_data = df[Config.PM_COL].dropna()

    axes[0, 0].hist(ub_data, bins=10, alpha=0.7, color=COLORS['primary'], edgecolor='black', linewidth=0.5)
    axes[0, 0].set_xlabel('UserBenchmark Score', fontsize=10)
    axes[0, 0].set_ylabel('Частота', fontsize=10)
    axes[0, 0].set_title('UserBenchmark: распределение', fontsize=11, fontweight='bold')
    axes[0, 0].grid(True, alpha=0.3)

    axes[0, 1].hist(pm_data, bins=10, alpha=0.7, color=COLORS['secondary'], edgecolor='black', linewidth=0.5)
    axes[0, 1].set_xlabel('PassMark CPU Mark', fontsize=10)
    axes[0, 1].set_ylabel('Частота', fontsize=10)
    axes[0, 1].set_title('PassMark: распределение', fontsize=11, fontweight='bold')
    axes[0, 1].grid(True, alpha=0.3)

    bp = axes[1, 0].boxplot([ub_data, pm_data], labels=['UserBenchmark', 'PassMark'], patch_artist=True, showmeans=True,
                            medianprops=dict(color='red', linewidth=2))
    for patch, color in zip(bp['boxes'], [COLORS['primary'], COLORS['secondary']]):
        patch.set_facecolor(color)
        patch.set_alpha(0.7)
    axes[1, 0].set_yscale('log')
    axes[1, 0].set_ylabel('Балл производительности (log)', fontsize=10)
    axes[1, 0].set_title('Box Plot (логарифмическая шкала)', fontsize=11, fontweight='bold')
    axes[1, 0].grid(True, alpha=0.3, axis='y')

    ub_norm = (ub_data - ub_data.min()) / (ub_data.max() - ub_data.min())
    pm_norm = (pm_data - pm_data.min()) / (pm_data.max() - pm_data.min())
    axes[1, 1].hist(ub_norm, bins=10, alpha=0.7, label='UserBenchmark (norm)', color=COLORS['primary'],
                    edgecolor='black', linewidth=0.5)
    axes[1, 1].hist(pm_norm, bins=10, alpha=0.7, label='PassMark (norm)', color=COLORS['secondary'], edgecolor='black',
                    linewidth=0.5)
    axes[1, 1].set_xlabel('Нормализованный балл [0, 1]', fontsize=10)
    axes[1, 1].set_ylabel('Частота', fontsize=10)
    axes[1, 1].set_title('Нормализованное распределение', fontsize=11, fontweight='bold')
    axes[1, 1].legend(fontsize=9)
    axes[1, 1].grid(True, alpha=0.3)

    plt.tight_layout()
    save_figure(fig, 'fig2_distribution.png')


def plot_metrics_bar(metrics_df, metric, filename, ascending=False, ylabel=None):
    """Fig 3-6: Bar plot метрик"""
    if metrics_df.empty or metric not in metrics_df.columns:
        return
    df = metrics_df[metrics_df[metric].notna()].copy()
    if df.empty:
        return
    df = df.sort_values(metric, ascending=ascending)
    fig, ax = plt.subplots(figsize=(10, 6))
    colors = [COLORS['methods'][i % len(COLORS['methods'])] for i in range(len(df))]
    bars = ax.barh(df['Method'], df[metric], color=colors, edgecolor='black', linewidth=0.8, alpha=0.9)
    for bar, val in zip(bars, df[metric]):
        label = f'{val:.1f}%' if metric == 'MAPE' else (
            f'{val:.3f}' if metric in ['Pearson', 'Spearman'] else f'{val:.4f}')
        ax.text(val + (bar.get_width() * 0.02), bar.get_y() + bar.get_height() / 2, label, ha='left', va='center',
                fontsize=9)
    ax.set_xlabel(ylabel or metric, fontsize=11)
    ax.set_title(f'Сравнение методов нормализации по {metric}', fontsize=13, fontweight='bold', pad=20)
    ax.grid(True, alpha=0.3, axis='x')
    ax.set_axisbelow(True)
    best_idx = df[metric].idxmin() if metric in ['MAE', 'RMSE', 'MAPE'] else df[metric].idxmax()
    if best_idx in df.index:
        best_method = df.loc[best_idx, 'Method']
        for method, bar in zip(df['Method'], bars):
            if method == best_method:
                bar.set_edgecolor(COLORS['success'])
                bar.set_linewidth(2.5)
    plt.tight_layout()
    save_figure(fig, filename)


def generate_all_plots(df, metrics_df):
    """Генерирует все графики"""
    print("\n" + "=" * 70)
    print("ШАГ 3: ГЕНЕРАЦИЯ ГРАФИКОВ")
    print("=" * 70)
    Config.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    if not df.empty and Config.UB_COL in df.columns and Config.PM_COL in df.columns:
        plot_scatter_raw(df)
        plot_distribution(df)
    if not metrics_df.empty:
        plot_metrics_bar(metrics_df, 'MAE', 'fig3_methods_mae.png', ascending=False, ylabel='Mean Absolute Error')
        plot_metrics_bar(metrics_df, 'RMSE', 'fig4_methods_rmse.png', ascending=False, ylabel='Root Mean Square Error')
        plot_metrics_bar(metrics_df, 'Pearson', 'fig5_methods_pearson.png', ascending=True,
                         ylabel='Pearson Correlation')
        plot_metrics_bar(metrics_df, 'Spearman', 'fig6_methods_spearman.png', ascending=True,
                         ylabel='Spearman Correlation')


# ЧАСТЬ 5: ОТЧЁТЫ

def generate_report(metrics_df, df):
    """Генерирует отчёты"""
    print("\n" + "=" * 70)
    print("ШАГ 4: ГЕНЕРАЦИЯ ОТЧЁТА")
    print("=" * 70)

    print("\n📝 LaTeX таблица для статьи:")
    print("-" * 70)
    print("\\begin{table}[H]")
    print("\\centering")
    print("\\caption{Сравнение методов нормализации производительности}")
    print("\\label{tab:normalization_results}")
    print("\\begin{tabular}{lccccc}")
    print("\\toprule")
    print(
        "\\textbf{Метод} & \\textbf{MAE} & \\textbf{RMSE} & \\textbf{MAPE, \\%} & \\textbf{Pearson} & \\textbf{Spearman} \\\\")
    print("\\midrule")
    for _, r in metrics_df.iterrows():
        mape_val = f"{r['MAPE']:.2f}" if pd.notna(r.get('MAPE')) else "N/A"
        print(
            f"{r['Method']} & {r['MAE']:.4f} & {r['RMSE']:.4f} & {mape_val} & {r['Pearson']:.4f} & {r['Spearman']:.4f} \\\\")
    print("\\bottomrule")
    print("\\end{tabular}")
    print("\\end{table}")
    print("-" * 70)

    latex_file = Config.OUTPUT_DIR / 'results_table.tex'
    with open(latex_file, 'w', encoding='utf-8') as f:
        f.write(
            "\\begin{table}[H]\n\\centering\n\\caption{Сравнение методов нормализации производительности}\n\\label{tab:normalization_results}\n\\begin{tabular}{lccccc}\n\\toprule\n\\textbf{Метод} & \\textbf{MAE} & \\textbf{RMSE} & \\textbf{MAPE, \\%} & \\textbf{Pearson} & \\textbf{Spearman} \\\\\n\\midrule\n")
        for _, r in metrics_df.iterrows():
            mape_val = f"{r['MAPE']:.2f}" if pd.notna(r.get('MAPE')) else "N/A"
            f.write(
                f"{r['Method']} & {r['MAE']:.4f} & {r['RMSE']:.4f} & {mape_val} & {r['Pearson']:.4f} & {r['Spearman']:.4f} \\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n\\end{table}\n")
    print(f"✅ Сохранено: {latex_file}")

    best_mae = metrics_df.loc[metrics_df['MAE'].idxmin()]
    best_pearson = metrics_df.loc[metrics_df['Pearson'].idxmax()]
    md_file = Config.OUTPUT_DIR / 'report.md'
    with open(md_file, 'w', encoding='utf-8') as f:
        f.write(f"# Отчёт: Кросс-бенчмарк нормализация\n\n**Дата:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")
        f.write(f"## Данные\n- Моделей для анализа: {len(df)}\n")
        f.write(f"- UserBenchmark: [{df[Config.UB_COL].min():.1f}, {df[Config.UB_COL].max():.1f}]\n")
        f.write(f"- PassMark: [{df[Config.PM_COL].min():.1f}, {df[Config.PM_COL].max():.1f}]\n\n")
        f.write(f"## Результаты\n- **Лучший по MAE:** {best_mae['Method']} ({best_mae['MAE']:.4f})\n")
        f.write(f"- **Лучший по Pearson:** {best_pearson['Method']} ({best_pearson['Pearson']:.4f})\n\n")
        f.write(f"## Полная таблица\n\n{metrics_df.to_markdown(index=False, floatfmt='.4f')}")
    print(f"✅ Сохранено: {md_file}")

# ГЛАВНАЯ ФУНКЦИЯ

def main():
    parser = argparse.ArgumentParser(description='Кросс-бенчмарк анализ: загрузка данных + метрики + графики')
    parser.add_argument('--synthetic', action='store_true', help='Использовать синтетические данные')
    parser.add_argument('--min-samples', type=int, default=50, help='Минимум тестов для UB')
    parser.add_argument('--timeout', type=int, default=15, help='Таймаут загрузки')
    args = parser.parse_args()

    Config.MIN_SAMPLES_UB = args.min_samples
    Config.TIMEOUT = args.timeout
    Config.setup()

    start_time = datetime.now()

    print("=" * 70)
    print("🔬 КРОСС-БЕНЧМАРК АНАЛИЗ: ПОЛНЫЙ АВТОМАТИЧЕСКИЙ СКРИПТ")
    print(f"   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # ===== ШАГ 1: ЗАГРУЗКА ДАННЫХ =====
    print("\n" + "=" * 70)
    print("ШАГ 1: ЗАГРУЗКА И ОБРАБОТКА ДАННЫХ")
    print("=" * 70)

    if args.synthetic:
        print("\n🎭 Режим: синтетические данные")
        df_ub = generate_synthetic_ub(300)
        df_pm = generate_synthetic_pm(30)
    else:
        print("\n🌐 Режим: реальные данные")
        df_ub = load_with_cache(Config.URLS['userbenchmark'], Config.CACHE_DIR / 'ub_cpu.csv', Config.TIMEOUT)
        df_pm = load_with_cache(Config.URLS['passmark_sample'], Config.CACHE_DIR / 'pm_sample.csv', Config.TIMEOUT)

    if df_ub is None or df_ub.empty:
        print("⚠ UserBenchmark не загружен, используем синтетические данные")
        df_ub = generate_synthetic_ub(300)
    if df_pm is None or df_pm.empty:
        print("⚠ PassMark не загружен, используем синтетические данные")
        df_pm = generate_synthetic_pm(30)

    df_ub = process_ub(df_ub, Config.MIN_SAMPLES_UB)
    df_pm = process_pm(df_pm)

    if df_ub.empty or df_pm.empty:
        print("❌ Один из DataFrame пуст после обработки")
        sys.exit(1)

    merged = find_common_models(df_ub, df_pm)
    if merged.empty:
        print("⚠ Не найдено общих моделей, используем синтетические данные")
        df_ub = generate_synthetic_ub(300)
        df_pm = generate_synthetic_pm(30)
        df_ub = process_ub(df_ub, Config.MIN_SAMPLES_UB)
        df_pm = process_pm(df_pm)
        merged = find_common_models(df_ub, df_pm)

    merged.to_csv(Config.OUTPUT_DIR / 'merged_data.csv', index=False)
    print(f"\n✅ Сохранено: {Config.OUTPUT_DIR / 'merged_data.csv'}")

    # ===== ШАГ 2: РАСЧЁТ МЕТРИК =====
    metrics_df = calculate_all_metrics(merged)
    if metrics_df is None:
        print("\n❌ Ошибка расчёта метрик")
        sys.exit(1)

    # ===== ШАГ 3: ГЕНЕРАЦИЯ ГРАФИКОВ =====
    generate_all_plots(merged, metrics_df)

    # ===== ШАГ 4: ОТЧЁТЫ =====
    generate_report(metrics_df, merged)

    # ===== ИТОГИ =====
    elapsed = (datetime.now() - start_time).total_seconds()
    print("\n" + "=" * 70)
    print("✅ АНАЛИЗ ЗАВЕРШЁН")
    print("=" * 70)
    print(f"\n⏱ Время выполнения: {elapsed:.2f} сек")
    print(f"\n📁 Созданные файлы:")
    print(f"  • {Config.OUTPUT_DIR / 'merged_data.csv'}")
    print(f"  • {Config.OUTPUT_DIR / 'normalization_results.csv'}")
    print(f"  • {Config.OUTPUT_DIR / 'results_table.tex'}")
    print(f"  • {Config.OUTPUT_DIR / 'report.md'}")
    print(f"  • {Config.FIGURES_DIR}/:")
    for f in sorted(Config.FIGURES_DIR.glob('*.png')):
        print(f"      - {f.name} ({f.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()