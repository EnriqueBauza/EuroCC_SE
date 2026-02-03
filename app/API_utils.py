from fastapi import FastAPI, Depends
from pydantic import BaseModel
from typing import List
from typing import List, Dict, Union, Tuple, Any
import traceback
import numpy as np


class ExpertsResponse:
    """
    Represents the response containing relevant experts and their associated merits.

    Attributes:
        relevant_experts (Dict[str, Dict[str, Union[float, List[Tuple[models.Merit, float, str]]]]]): 
            A dictionary where keys are expert names and values contain their relevance score 
            and associated merits with scores and match types.
    """

    def __init__(self, experts: Dict[str, Dict[str, Union[float, List[Tuple[Any, float, str]]]]]):
        """
        Initializes the ExpertsResponse object.

        Args:
            experts (Dict[str, Dict[str, Union[float, List[Tuple[Any, float, str]]]]]): 
                A dictionary containing experts, their relevance scores, and associated merits.
        """
        self.experts = experts

    def to_dict(self) -> Dict[str, Any]:

        def serialize_value(value):
            """Handle non-serializable values like numpy arrays."""
            if isinstance(value, np.ndarray):
                if value.size == 1:
                    return float(value)  # Convert single-element array to scalar
                return value.tolist()  # Convert multi-dimensional array to list
            return value  # Return as-is for serializable types
    
        try:
            return {
                "experts": [
                    {
                        "expert": expert,
                        "relevance": serialize_value(data["relevance"]),
                        "merits": [
                            {
                                "title": merit.title_or,
                                "type": merit.type,
                                "year": merit.pub_date,
                                "url": merit.url,
                                "score": serialize_value(score),
                                "match_type": match_type,
                            }
                            for merit, score, match_type in data["merits"]
                        ],
                    }
                    for expert, data in self.experts.items()
                ],
                "debug": {
                    "raw_data": repr(self.experts),
                },
            }
        except Exception as e:
            return {
                "status": "error",
                "message": f"Failed to serialize: {str(e)}",
                "debug": {
                    "traceback": traceback.format_exc(),
                    "raw_data": repr(getattr(self, "experts", "undefined")),
                },
            }

    def print_expert_merits(self):
        """
        Prints the merits of each expert along with their scores and match types.
        """
        for expert, data in self.experts.items():
            print(f"{expert} merits:\n")
            for merit, score, match_type in data["merits"]:
                print(f"  {merit.title_or}, {score}, {match_type}")
            print("\n")