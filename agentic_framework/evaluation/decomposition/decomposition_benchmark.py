import pandas as pd
from agentic_framework.model_runtime import model_session
from agentic_framework.llm_client import decompose_question
from time import perf_counter
from pathlib import Path
import json

"""MODELS_LIST = [
    "Qwen/Qwen3-Coder-30B-A3B-Instruct",
    "Qwen/Qwen3-235B-A22B-Instruct-2507",
]"""
MODELS_LIST = [
    #"Qwen/Qwen3-30B-A3B-Instruct-2507",
    "Qwen/Qwen3.5-9B"
]
BASE_DIR = Path(__file__).resolve().parents[1]
CASES_PATH = BASE_DIR / "cases" / "sql_benchmark_cases_50.json"
RESULTS_PATH = BASE_DIR / "decomposition" / "decomposition_results.json"
RESULTS_PATH_V2 = BASE_DIR / "decomposition" / "decomposition_prompt_v2.json"
RESULTS_PATH_V2_9B = BASE_DIR / "decomposition" / "decomposition_prompt_v2_9B.json"

def normalise(x):
    if isinstance(x, str):
        return x.casefold()
    else:
        return x

def get_set_requirements(requirements):
    relevant_metrics = {"metric", "start_year", "end_year", "country_code"}
    relevant_requirements_set = set()
    for requirement in requirements:
        relevant_requirements = {k: normalise(v) 
                                for k, v in requirement.items() 
                                if k in relevant_metrics}
        relevant_requirements_set.add(tuple(sorted(relevant_requirements.items())))
    return relevant_requirements_set
    

def run_decomp_benchmark(questions_path, model, limit=None):
    
    with open(questions_path, "r") as file:
        questions_and_selections_benchmark = json.load(file)
    results = []
    q_counts = 0
    for q in questions_and_selections_benchmark:
        question = q["question"]
        gt_selections = q['selections']
        start = perf_counter()
        try:
            with model_session(
                    selected_model=model,
                    allow_fallback=False,
                ):
                
                llm_output = decompose_question(question)
            llm_requirements = llm_output['requirements']
            llm_req_set = get_set_requirements(llm_requirements)
            error = None
        except ValueError as exc:
            llm_requirements = []
            llm_req_set = set()
            llm_output = {"status": None}
            error = str(exc)
        decomp_time = perf_counter() - start
        decomp_time = round(decomp_time, 4)
        sel_set = get_set_requirements(gt_selections)
        result_dict = {
                        "q_id": q['id'],
                        "model": model,
                        "question": question,
                        "llm_question_status": llm_output['status'],
                        "llm_req": llm_requirements,
                        "gt_requirements": gt_selections,
                        "decomp_time": decomp_time,
                        "error": error}
        if llm_req_set == sel_set:
            result_dict["correct"] = 1
            result_dict["differences"] = None
        else: 
            result_dict["correct"] = 0
            result_dict["differences"] = llm_req_set - sel_set 
        q_counts +=1
        results.append(result_dict)
        if q_counts == limit:
            break
    return results


def main_decomp_benchmark(questions_path, models_list, limit=None):
    benchmark_results = []
    for model in models_list:
        results = run_decomp_benchmark(questions_path, model, limit=limit)
        df_results = pd.DataFrame(results)
        benchmark_results.append(df_results)
    return pd.concat(benchmark_results, ignore_index=True)


if __name__ == "__main__":
    results = main_decomp_benchmark(CASES_PATH, MODELS_LIST)
    results.to_json(
        RESULTS_PATH_V2_9B,
        orient="records",
        indent=4
    )