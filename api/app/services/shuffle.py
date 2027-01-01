import random


def shuffled(items: list, seed: str) -> list:
    # Returns a shuffled copy. The same seed always gives the same order.
    copy = list(items)
    random.Random(seed).shuffle(copy)
    return copy


def question_order(attempt_id: int, question_ids: list[int]) -> list[int]:
    return shuffled(question_ids, f"attempt:{attempt_id}")


def option_order(attempt_id: int, question_id: int, option_count: int) -> list[int]:
    # The original option positions, listed in the order this student sees them.
    return shuffled(list(range(option_count)), f"attempt:{attempt_id}:question:{question_id}")