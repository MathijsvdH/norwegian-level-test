# Generated question check

| Model | Passed checks | Avg LLM calls | Avg seconds |
|---|---|---|---|
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | 0/16 | 10.94 | 97.4 |
| qwen3.5:9b | 10/16 | 4.44 | 14.5 |
| gemma4:12b | 15/16 | 3.62 | 18.4 |

Rejected questions per check:

| Model | answer_in_sentence | hint_gives_answer | invalid_output | repeated_word | unsolvable | wrong_word_class |
|---|---|---|---|---|---|---|
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | 5 | 4 | 62 | 0 | 1 | 6 |
| qwen3.5:9b | 2 | 0 | 4 | 1 | 14 | 16 |
| gemma4:12b | 4 | 3 | 0 | 4 | 7 | 3 |

Fill in the last three columns with y/n.

| Model | Level | Area | Topic | Sentence | Hint | Answers | Correct Norwegian? | One right answer? | Right level? |
|---|---|---|---|---|---|---|---|---|---|
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | A1 | word_order |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | A1 | noun_gender |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | A1 | verb_tense |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | A1 | preposition |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | A2 | word_order |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | A2 | noun_gender |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | A2 | verb_tense |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | A2 | preposition |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | B1 | word_order |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | B1 | noun_gender |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | B1 | verb_tense |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | B1 | preposition |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | B2 | word_order |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | B2 | noun_gender |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | B2 | verb_tense |  | FAILED |  |  |  |  |  |
| hf.co/norallm/normistral-7b-warm-instruct:Q4_K_M | B2 | preposition |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | A1 | word_order |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | A1 | noun_gender | nature | Jeg så en ___ (stor) trær i dag. |  | stort |  |  |  |
| qwen3.5:9b | A1 | verb_tense | nature | I går ___ vi soloppgang over fjellet. | (å se) | så |  |  |  |
| qwen3.5:9b | A1 | preposition | nature | Vi kan se fuglene ___ treet. |  | i |  |  |  |
| qwen3.5:9b | A2 | word_order |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | A2 | noun_gender | money | Jeg har ingen penger, så jeg kan ikke kjøpe ___ billett. |  | en / ei |  |  |  |
| qwen3.5:9b | A2 | verb_tense | friends | Jeg ___ i går at vennene mine kom sent til festen. | [å forstå] | forsto |  |  |  |
| qwen3.5:9b | A2 | preposition | transport | Vi reiste med tog til Oslo, men vi mistet bagasjen ___ stasjonen. |  | på |  |  |  |
| qwen3.5:9b | B1 | word_order | sports | Etterpå ___, | (jeg fotball, spilte) | spilte jeg fotball |  |  |  |
| qwen3.5:9b | B1 | noun_gender | weather | Det er kaldt ute, så jeg har kjøpt ___ varm kopp kaffe for meg selv. |  | en / ett |  |  |  |
| qwen3.5:9b | B1 | verb_tense | family | Min sønn har aldri ___ en bryllupsgave for sin mor, selv om det er hennes fødselsdag i morgen. | (å gi) | gitt |  |  |  |
| qwen3.5:9b | B1 | preposition |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | B2 | word_order |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | B2 | noun_gender | housing | Da vi flyttet inn i den nye leiligheten, oppdaget vi at ___ vinduer var for store og ikke isolerte nok til vinter. |  | de |  |  |  |
| qwen3.5:9b | B2 | verb_tense |  | FAILED |  |  |  |  |  |
| qwen3.5:9b | B2 | preposition |  | FAILED |  |  |  |  |  |
| gemma4:12b | A1 | word_order | holidays | Etter skolen ___ til stranden. | (jeg, drar) | drar jeg |  |  |  |
| gemma4:12b | A1 | noun_gender | housing | Jeg bor i ___ store hus. | stor | et |  |  |  |
| gemma4:12b | A1 | verb_tense | technology | Jeg ___ (å bruke) mobilen min nå. | å bruke | bruker |  |  |  |
| gemma4:12b | A1 | preposition | nature | Vi går ___ fjellet i dag. |  | på |  |  |  |
| gemma4:12b | A2 | word_order | technology | I morgen ___ en ny telefon. | (jeg, kjøper) | kjøper jeg |  |  |  |
| gemma4:12b | A2 | noun_gender | money | Jeg kjøpte ___ nye bil i går. | ny | en |  |  |  |
| gemma4:12b | A2 | verb_tense | money | I ___ (kjøpe) en ny jakke i går fordi den var på salg. | kjøpe | kjøpte |  |  |  |
| gemma4:12b | A2 | preposition | work | Jeg jobber ___ et kontor i sentrum. |  | på |  |  |  |
| gemma4:12b | B1 | word_order |  | FAILED |  |  |  |  |  |
| gemma4:12b | B1 | noun_gender | technology | Jeg har kjøpt ___ nye laptopen min fordi den gamle ble ødelagt. |  | en |  |  |  |
| gemma4:12b | B1 | verb_tense | money | Jeg ___ (betale) regningen i går, så nå har jeg ikke mer penger igjen. | betale | betalte |  |  |  |
| gemma4:12b | B1 | preposition | food | Jeg gleder meg til å spise middag ___ restauranten i kveld. |  | på |  |  |  |
| gemma4:12b | B2 | word_order | work | I morgen ___ en ny strategi for effektivisering av arbeidsflyten. | (ledelsen innføre, vil) | vil ledelsen innføre / skal ledelsen innføre / blir ledelsen innført |  |  |  |
| gemma4:12b | B2 | noun_gender | housing | Det er viktig å vurdere ___ sosiale konsekvenser av den raske urbaniseringen i storbyene. | sosial | de |  |  |  |
| gemma4:12b | B2 | verb_tense | school | Da læreren kom inn i klasserommet, ___ elevene allerede begynt å skrive på oppgavene sine. (å begynne) | å begynne | had |  |  |  |
| gemma4:12b | B2 | preposition | school | Læreren la vekt på at elevene må ta ansvar ___ sine egne læringsprosesser for å lykkes i videre utdanning. |  | for |  |  |  |
