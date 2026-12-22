import argparse
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.io as pio


def load_results(results_path):

    df = pd.read_json(
        results_path,
        lines=True,
    )

    df["model_short"] = (
        df["model"].str.split("/").str[-1]
    )

    return df


def summarize_results(df):

    df = df.copy()

    df["confirmed_correct"] = (
        df["status"] == "correct"
    )

    df["review_required"] = (
        df["status"] == "review_required"
    )

    df["failed"] = (
        df["status"].str.endswith("_failed")
    )

    summary = (
        df.groupby("model_short")
        .agg(
            attempts=("question_id", "size"),
            correct=("confirmed_correct", "sum"),
            review_required=("review_required", "sum"),
            failed=("failed", "sum"),
            execution_rate=("sql_valid", "mean"),
            accuracy=("confirmed_correct", "mean"),
            mean_latency=("sql_latency_seconds", "mean"),
            median_latency=("sql_latency_seconds", "median"),
            std_latency=("sql_latency_seconds", "std"),
            p95_latency=(
                "sql_latency_seconds",
                lambda x: x.quantile(0.95),
            ),
        )
        .reset_index()
    )

    summary["accuracy"] *= 100
    summary["execution_rate"] *= 100

    return summary


def create_figures(df, summary):

    figures = []

    # 1. Mean latency per model

    figures.append(
        px.bar(
            summary.sort_values("mean_latency"),
            x="model_short",
            y="mean_latency",
            color="model_short",
            title="Mean SQL Generation Latency",
            labels={
                "mean_latency": "Latency (seconds)",
                "model_short": "Model",
            },
        )
    )

    # 2. Accuracy versus latency

    figures.append(
        px.scatter(
            summary,
            x="mean_latency",
            y="accuracy",
            color="model_short",
            text="model_short",
            title="Confirmed Accuracy vs Latency",
            labels={
                "mean_latency": "Mean latency (seconds)",
                "accuracy": "Confirmed accuracy (%)",
            },
        )
    )

    # 3. Latency distribution

    figures.append(
        px.box(
            df,
            x="model_short",
            y="sql_latency_seconds",
            color="model_short",
            points="all",
            title="SQL Generation Latency Distribution",
        )
    )

    # 4. Mean latency per question

    question_latency = (
        df.groupby(["model_short", "question_id"])
        ["sql_latency_seconds"]
        .mean()
        .reset_index()
    )

    figures.append(
        px.bar(
            question_latency,
            x="question_id",
            y="sql_latency_seconds",
            color="model_short",
            barmode="group",
            title="Mean Latency per Question",
        )
    )

    # 5. Correctness heatmap

    correctness = (
        df.assign(
            confirmed_correct=df["status"].eq("correct")
        )
        .pivot_table(
            index="model_short",
            columns="question_id",
            values="confirmed_correct",
            aggfunc="mean",
        )
    )

    figures.append(
        px.imshow(
            correctness * 100,
            text_auto=".0f",
            zmin=0,
            zmax=100,
            color_continuous_scale="RdYlGn",
            title="Confirmed Accuracy per Question (%)",
            aspect="auto",
        )
    )

    # 6. Evaluation status distribution

    status_counts = (
        df.groupby(["model_short", "status"])
        .size()
        .reset_index(name="count")
    )

    figures.append(
        px.bar(
            status_counts,
            x="model_short",
            y="count",
            color="status",
            barmode="stack",
            title="Evaluation Status Distribution",
        )
    )

    return figures


def generate_report(results_path):

    results_path = Path(results_path)

    df = load_results(results_path)

    summary = summarize_results(df)

    figures = create_figures(df, summary)

    output_path = results_path.with_name(
        f"{results_path.stem}_report.html"
    )

    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>SQL Benchmark Report</title>
        <style>
            body {
                font-family: Arial, sans-serif;
                max-width: 1400px;
                margin: 40px auto;
                padding: 20px;
            }
            table {
                border-collapse: collapse;
                width: 100%;
            }
            th, td {
                padding: 12px;
                border-bottom: 1px solid #ddd;
                text-align: left;
            }
        </style>
    </head>
    <body>
        <h1>SQL Model Benchmark Report</h1>
    """

    html += f"""
        <p>
            Models: {df['model'].nunique()} |
            Questions: {df['question_id'].nunique()} |
            Experiments: {len(df)}
        </p>
        <h2>Summary Statistics</h2>
    """

    html += summary.round(3).to_html(
        index=False,
        escape=True,
    )

    for index, figure in enumerate(figures):

        html += pio.to_html(
            figure,
            full_html=False,
            include_plotlyjs=True if index == 0 else False,
        )

    html += "</body></html>"

    output_path.write_text(
        html,
        encoding="utf-8",
    )

    summary.to_csv(
        results_path.with_name(
            f"{results_path.stem}_summary.csv"
        ),
        index=False,
    )

    print(summary.to_string(index=False))

    print(f"\nReport saved to: {output_path}")

    return output_path


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("results_path", type=Path)

    args = parser.parse_args()

    generate_report(args.results_path)

