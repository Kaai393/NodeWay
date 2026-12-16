"""One set of bounds and wire names for the forms, file reader and API."""

from typing import NamedTuple


class Parameter(NamedTuple):
    field: str
    api_name: str
    title: str
    minimum: int | float
    maximum: int | float
    step: int | float

    def accepts(self, value):
        types = (int,) if isinstance(self.step, int) else (int, float)
        return type(value) in types and self.minimum <= value <= self.maximum


COMMON = (
    Parameter("maxTokens", "max_tokens", "Max tokens", 1, 1_000_000, 1),
    Parameter("temperature", "temperature", "Temperature", 0, 2, 0.05),
    Parameter("topP", "top_p", "Top P", 0, 1, 0.05),
)
TEXT_ONLY = (
    Parameter("frequencyPenalty", "frequency_penalty", "Frequency penalty", -2, 2, 0.05),
    Parameter("presencePenalty", "presence_penalty", "Presence penalty", -2, 2, 0.05),
    Parameter("bestOf", "best_of", "Best of", 1, 20, 1),
    Parameter("logprobs", "logprobs", "Log probabilities", 0, 5, 1),
)
EXTENSIONS = (
    Parameter("topK", "top_k", "Top K", 1, 1_000_000, 1),
    Parameter("minP", "min_p", "Min P", 0, 1, 0.01),
    Parameter("repetitionPenalty", "repetition_penalty", "Repetition penalty", 0.01, 10, 0.01),
)
TEXT_OPTIONS = (*COMMON, *TEXT_ONLY, *EXTENSIONS)
TEXT_FIELDS = {p.field for p in TEXT_ONLY + EXTENSIONS} | {
    "suffix",
    "echo",
    "stop",
    "completionSeed",
}
