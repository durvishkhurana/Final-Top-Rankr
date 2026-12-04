"""Offline stand-in for the language model, switched on with AI_DEMO=true.

Every AI feature gets a fixed, schema-valid answer chosen by simple rules on the
prompt, so the whole platform can be shown on one laptop with no provider key and no
network. Answers are written by hand here; numbers in them still come from code.
"""

import hashlib
import json
import re
from typing import Any

from judge import baselines, templates


def _pick(prompt: str, options: list[Any]) -> Any:
    """The same prompt always gets the same option; different prompts spread out."""
    return options[int(hashlib.sha256(prompt.encode()).hexdigest(), 16) % len(options)]


def family(code: str) -> str:
    if "chi_n" in code or "cma" in code.lower():
        return "CMA-ES"
    if "mutant" in code or "CR" in code:
        return "differential evolution"
    if "sigma" in code:
        return "(1+1) evolution strategy"
    return "random search"


ANALYSIS = {
    "CMA-ES": dict(
        population_based=True, mutation="Gaussian sampling from an adapted covariance matrix",
        crossover="weighted recombination of the best samples into a new mean",
        selection="truncation: the best half of each generation updates the model",
        restarts="restarts with a larger population when progress stalls",
        local_search="none",
        summary="A covariance matrix adaptation evolution strategy. It learns the shape of "
                "the landscape from successful steps and adapts both the step size and the "
                "search directions, with restarts when it stalls."),
    "differential evolution": dict(
        population_based=True, mutation="difference of two random members added to a third",
        crossover="binomial crossover with at least one coordinate from the mutant",
        selection="one-to-one: a trial replaces its parent when it is no worse",
        restarts="none", local_search="none",
        summary="Classic differential evolution (rand/1/bin) evaluated in batches. Steps "
                "scale with the spread of the population, so the search narrows on its own "
                "as the population converges."),
    "(1+1) evolution strategy": dict(
        population_based=False, mutation="Gaussian step with a single global step size",
        crossover="none", selection="keep the child only when it is no worse",
        restarts="none", local_search="the whole method is a local search",
        summary="A (1+1) evolution strategy with the one-fifth success rule. It moves one "
                "point at a time and grows or shrinks its step after each success or "
                "failure, which makes it fast on smooth bowls but prone to stalling."),
    "random search": dict(
        population_based=False, mutation="none", crossover="none", selection="none",
        restarts="none", local_search="none",
        summary="Pure random sampling of the box in one batch. Nothing learned from one "
                "point is used for the next, so it is a useful floor to compare against."),
}

COACH = {
    "CMA-ES": ("The runs keep improving for most of the budget and end close together, so "
               "the method is stable on this problem.",
               "Try a larger population on the first restart to explore more basins."),
    "differential evolution": (
        "Progress is steady but slow late in the run: the population is still spread out "
        "when the budget ends.",
        "Lower the population size so more generations fit in the budget."),
    "(1+1) evolution strategy": (
        "The runs improve quickly at first and then stop: the step size shrinks until new "
        "points are almost identical to the current one.",
        "Restart from a new random point with a fresh step size when nothing improves for "
        "a while."),
    "random search": (
        "The best value barely moves after the first samples, because each point ignores "
        "everything learned before it.",
        "Keep the best point and sample around it with a shrinking radius."),
}

FOLLOW_UPS = [
    "Which line of your code causes that, and what would you change to test your idea?",
    "If you doubled the evaluation budget, would your answer change? Why or why not?",
    "What would the convergence curve look like if you fixed the problem you describe?",
]

CHALLENGER_NEXT = {
    "random search": ("one_plus_one_es", "A (1+1) evolution strategy with step-size control.",
                      "Replaced blind sampling with a step that keeps what works."),
    "(1+1) evolution strategy": ("minimal_de", "Differential evolution with batch evaluation.",
                                 "Moved to a population so one bad basin no longer traps "
                                 "the search."),
    "differential evolution": ("cmaes", "CMA-ES with restarts.",
                               "Adapted the search distribution to the landscape and added "
                               "restarts when progress stalls."),
    "CMA-ES": ("cmaes", "CMA-ES with restarts, kept.",
               "The champion is already strong; kept it to confirm the result on new seeds."),
}


def _code(name: str) -> str:
    return baselines.source(name) if name == "cmaes" else templates.source(name)


def _section(prompt: str, start: str, end: str) -> str:
    m = re.search(re.escape(start) + r"(.*?)" + re.escape(end), prompt, re.S)
    return m.group(1).strip() if m else ""


def answer(feature: str, prompt: str) -> dict[str, Any]:
    fam = family(_section(prompt, "```python", "```") or prompt)
    if feature == "analysis":
        return {"family": fam, **ANALYSIS[fam]}
    if feature == "coach":
        diagnosis, suggestion = COACH[fam]
        return {"diagnosis": diagnosis, "suggestion": suggestion}
    if feature == "ai_baseline":
        return {"approach": "Differential evolution with batch evaluation.",
                "code": _code("minimal_de")}
    if feature == "challenger":
        code = _section(prompt, "```python", "```")
        name, approach, changes = CHALLENGER_NEXT[family(code) if code else "random search"]
        return {"approach": approach, "changes": changes, "code": _code(name)}
    if feature == "problem_builder":
        return {"name": "Weighted sphere (built)", "summary": "A smooth bowl whose axes have "
                "different weights.", "description": "The sum of squared coordinates, each "
                "weighted by its index, so later coordinates matter more.",
                "source": "import numpy as np\n\ndef f(X):\n"
                          "    w = np.arange(1, X.shape[1] + 1)\n"
                          "    return (w * X ** 2).sum(axis=1)\n",
                "lower": -5, "upper": 5, "dims": [5, 10], "level": "Easy",
                "tags": ["unimodal", "separable"]}
    if feature == "distractors":
        return {"distractors": ["elitism", "recombination", "annealing"]}
    if feature == "phrasings":
        return {"phrasings": [
            "Your run stopped improving after {last_improvement_evals} evaluations. Why?",
            "After {last_improvement_evals} evaluations your best value no longer changed. "
            "What in your code caused that?",
            "Explain why progress stalled at {last_improvement_evals} of {budget} "
            "evaluations in your run."]}
    if feature == "follow_up":
        return {"question": _pick(prompt, FOLLOW_UPS)}
    if feature == "grading":
        text = _section(prompt, "Answer:", "Follow-up question:").lower()
        strong = any(w in text for w in ("step", "restart", "diversity", "stuck", "basin"))
        unsure = any(w in text for w in ("not sure", "maybe", "guess"))
        return {"level": 0.25 if unsure else 0.75 if strong else 0.5,
                "rationale": "Names a concrete cause in the code, as the rubric asks."
                if strong and not unsure else "Does not tie the cause to the student's code.",
                "confidence": 0.4 if unsure else 0.8, "contradiction": unsure,
                "contradiction_note": "the answer guesses at a cause instead of pointing to "
                                      "anything in the code" if unsure else ""}
    if feature == "viva":
        return {"questions": [
            f"Walk me through one iteration of your {fam} loop.",
            "Which parameter would you tune first on a harder problem, and why?",
            "What happens in your code when a new point lands outside the bounds?"]}
    if feature == "similarity":
        scores = json.loads(_section(prompt, "platform:", "Submission A:") or "{}")
        high = max(scores.values(), default=0) > 0.9
        return {"verdict": "likely shared" if high else "possibly shared",
                "reasons": "Same structure and the same extra helper function; only names "
                           "differ." if high else "Both follow the same textbook algorithm, "
                           "but details differ."}
    if feature == "writeup":
        # restates the platform's verdicts, so the text is true for any comparison
        _, found, tail = prompt.partition("Facts (JSON):")
        facts = json.loads(tail) if found else {}
        order = facts.get("order_by_mean_aocc_best_first") or ["A"]
        lines = [f"Entry [{order[0]}] reached the best mean result on this problem."]
        for p in facts.get("pairs", []):
            a, b = p["pair"].split(" vs ")
            lines.append(f"[{p['verdict'][0]}] is significantly better than "
                         f"[{b if p['verdict'][0] == a else a}], with a {p['effect_size']} "
                         "effect." if "significantly" in p["verdict"] else
                         f"The data cannot tell [{a}] and [{b}] apart.")
        return {"text": " ".join(lines)}
    raise ValueError(f"no demo answer for {feature}")
