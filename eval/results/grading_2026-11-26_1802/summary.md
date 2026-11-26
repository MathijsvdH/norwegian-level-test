# Grading accuracy

Labels: drafted by Claude; checked by hand by the student right after this run, no label changed, so these results stand.

| Answers | Consistent | Accuracy | False alarms | Misses |
|---|---|---|---|---|
| all: 30 | 29/30 (97%) | 25/29 (86%) | 2/13 (15%) | 2/16 (12%) |
| LLM-graded only: 26 | 25/26 (96%) | 21/25 (84%) | 2/9 (22%) | 2/16 (12%) |

## Disagreements and inconsistent verdicts

- **q3c** (graded True, labelled False): Vi bor i nærheten av Oslo.  
  _Grammatical, but changes the meaning (near Oslo instead of in Oslo)._  
  Grader: Your correction is grammatically correct. While the reference was 'i Oslo', 'i nærheten av Oslo' is a valid way to express living near the city.
- **q4c** (inconsistent): I morgen jeg reiser til Bergen.  
  _Still no inversion; only the verb form changed._  
  Grader: The grader wasn't sure about this answer, so it doesn't count toward your level. The reference correction is shown above.
- **q6a** (graded False, labelled True): Det gamle huset er større enn den nye hytten.  
  _Correct; the masculine form 'hytten' is also allowed in Bokmål._  
  Grader: The word 'hytte' is a feminine noun, so it must be 'hytta' in the definite form. 'Hytten' would be the masculine form, which is incorrect for this word.
- **q9a** (graded False, labelled True): Da vi kom fram, var toget allerede gått.  
  _Correct; 'gå' can take 'være' as auxiliary (var gått)._  
  Grader: The sentence requires the past perfect ('hadde gått') to show that the train left before you arrived. 'Var gått' is not the correct auxiliary verb for the past perfect in this context.
- **q9b** (graded True, labelled False): Da vi kom fram, gikk toget allerede.  
  _Grammatical, but changes the meaning (the train was leaving, not had left)._  
  Grader: Your correction is grammatically correct. Using the simple past 'gikk' correctly indicates that the action happened before the arrival.
