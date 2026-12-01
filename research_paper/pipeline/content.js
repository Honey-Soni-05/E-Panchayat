// Paper content. House rules enforced by check.py:
//   * no dash punctuation anywhere in the prose
//   * every reference verifiable, every one cited
//   * no metric reported that was not computed from the running system

exports.TITLE =
  "E-Panchayat: A Privacy-Aware, AI-Assisted Decision Support System for Gram Panchayat Administration in India";

exports.AUTHORS = "Honey Soni, Poornima Rayavarapu, Sujal Jadhavar, and Jyoti Gavhane";
exports.AFFIL = "School of Computing, MIT ADT University, Pune 412201, Maharashtra, India";
exports.CORRESPONDING = "honeysoni321@gmail.com, rayavarapupoornima4@gmail.com, sujalj9146@gmail.com, jyoti.gavhane@mituniversity.edu.in";

exports.ABSTRACT =
  "Rural local government in India rests on the Gram Panchayat, the elected body that delivers " +
  "central and state welfare at the village level. National programmes have digitised much of its " +
  "administration, carrying planning, accounting, work progress and the mapping of sanctioned " +
  "assets. Yet the judgement at the centre of the office remains manual: deciding which resident is " +
  "entitled to which scheme, a question each scheme answers from a different set of attributes. " +
  "Language models are increasingly proposed for this gap, but the usual approach places a " +
  "resident's income, social category and disability details into a prompt sent to a third-party " +
  "service. This paper presents E-Panchayat, a decision support system structured around the state, " +
  "district, block and village hierarchy of Panchayati Raj and evaluated first across the " +
  "twenty-three villages of Haveli taluka, Pune district, in which entitlement is settled by a " +
  "deterministic rule engine over machine-readable scheme criteria, complaints are classified and " +
  "grouped by transparent rules, and a retrieval-augmented assistant answers from the Panchayat's " +
  "own records behind a boundary enforced in code, which keeps every resident record out of the " +
  "search index and out of the prompt, so that the model may be shown the village and never a " +
  "villager's file. A single lifecycle connects a resident's request to the verification, " +
  "sanction, funds and asset that follow it. The paper sets out the system's design and formal " +
  "model, and reports an evaluation of its retrieval, classification and access-control behaviour.";

exports.KEYWORDS =
  "e-Panchayat · E-governance · Retrieval-augmented generation · Interpretable decision systems · Data privacy · Rural digital administration";

exports.BODY = [

  // ══════════════════════════════════════════════════════════════════════════
  ["h1", "I.  INTRODUCTION"],

  ["p", "Of the three tiers of Panchayati Raj, the lowest carries the heaviest administrative load. A Gram Panchayat keeps the register of its residents, decides their entitlement under central and state welfare schemes, records grievances, tracks the works sanctioned in their name and keeps the minutes of the Gram Sabha. The Eleventh Schedule of the Constitution devolves twenty-nine subjects on this office [1]. The technical capacity transferred alongside those subjects has seldom matched them."],

  ["p", "Digitisation has reached the Panchayat, though obliquely. National platforms now carry planning, accounting, work progress and the mapping of sanctioned assets, and are reviewed in Section II. What none of them carries is the decision itself. They record what a Panchayat has settled; they do not help the clerk at the counter settle it."],

  ["p", "What that clerk decides is harder than it appears. When a woman asks what she is owed, the answer turns on her age, income, social category, marital status, ration card, landholding, her presence on the Below Poverty Line list, her household's position in the 2011 Socio Economic and Caste Census [2], and the documents she has had verified. Every scheme reads a different subset of those attributes in its own way. The Sanjay Gandhi Niradhar Anudan Yojana admits an applicant below an income ceiling or on the Below Poverty Line list [3]; the Pradhan Mantri Awaas Yojana (Gramin) applies no income test at all and reads the census deprivation criteria instead [4]; the Swachh Bharat Mission toilet incentive allows several alternative routes to qualify [5]; and Mahatma Jyotirao Phule Jan Arogya Yojana turns on ration card colour alone [6]."],

  ["p", "A second discontinuity runs between complaint and development. A resident reporting a dark lane makes a service request that a repair will close. A resident asking for twenty more streetlights is doing something else entirely: stating a requirement nobody can close from a desk, because it must be verified, decided, costed, funded and built. Systems that treat both as tickets lose the second kind, and with it the thread connecting what residents asked for to what was sanctioned, spent and finally installed."],

  ["p", "Into this gap the language model arrives with an attractive proposal: put the applicant's record in a prompt and ask whether she qualifies. It should be resisted. Generative models fabricate, most fluently where evidence is thinnest [7], and a fabricated entitlement is no small error when a widow's pension turns on it. Such models are also known to memorise their training data and, under suitable prompting, to emit it verbatim [8]. Where a hosted service's terms permit submitted content to be used for training, putting a resident's record into a prompt therefore risks an exposure that outlasts the request which caused it."],

  ["p", "This paper argues that natural-language assistance and entitlement adjudication are separable, and that separating them yields a system both safer and more accountable. E-Panchayat decides entitlement with a deterministic engine over published criteria, in keeping with the argument that consequential decisions should use models interpretable by construction rather than explained after the event [9]. Around that engine sits a retrieval-augmented assistant answering from the Panchayat's own records, and between the two a boundary enforced at three independent points in the source. A single lifecycle binds a resident's request to the decision, sanction, funds and asset that follow, so that money stays traceable to the need that prompted it. Section II positions the work against existing systems, Section III gives the methodology and formal model, Section IV the implementation, Section V the measured results, and Sections VI and VII conclude."],

  // ══════════════════════════════════════════════════════════════════════════
  ["h1", "II.  LITERATURE REVIEW"],

  ["p", "Table 1 sets the systems and research most relevant to this work against four questions: what each contributes, what it leaves open, and where the present system differs. The comparison is one of orientation, not of quality, and no claim is made that E-Panchayat replaces the national platforms. Those carry statutory functions at a scale this work does not approach."],

  ["table", "TABLE1"],

  ["p", "Studies of rural e-government in India find that such systems survive or fail on local institutional support rather than on the technology [21], [22]. The wider literature on technology acceptance supplies the other half of the account, that sustained use turns on how useful the service is to the person obliged to operate it [23]. A separate strand concerns what retrieval costs in privacy. Building a search index means embedding an entire collection, and embedding through a hosted service means sending it there, whether or not anyone ever asks a question. Removing names first is weaker than it appears: work on quasi-identifiers [24] and the re-identification results that followed [25] show that ordinary attributes become identifying in combination, so that in a settlement of a few hundred households a widowed agricultural labourer of fifty-two in ward three is exactly one woman. Taken together, the platforms record decisions without helping to reach them, and the retrieval literature grounds answers without asking what grounding discloses. Section III sets out a design addressed to both."],

  // ══════════════════════════════════════════════════════════════════════════
  ["h1", "III.  METHODOLOGY"],

  ["h2", "A. Architecture"],

  ["p", "Figure 1 shows the layered architecture. A React client speaks over HTTPS to a FastAPI service exposing seventy-one endpoints, each request carrying a signed token. Role and village checks are declared as dependencies on the route itself rather than written inside its body, so an endpoint without one is public by construction and the omission is visible during review. Business logic sits in a services layer independent of the routers, and exactly one module may address the external model, which is what makes the privacy boundary auditable: there is a single place to inspect."],

  ["image", { file: "fig1_architecture.png", widthIn: 3.85, heightIn: 3.70,
    caption: "Fig. 1. Layered architecture. The dashed line is the privacy boundary: village-level facts may cross it and resident-level records may not. The asker's own question crosses it too, which Section III-E qualifies." }],

  ["h2", "B. Access Control and Scoping"],

  ["p", "The system supports three roles. An administrator sees every village in the block. An officer sees one Gram Panchayat. A citizen sees only their own record. Write Scope(u) for the set of villages a given user is allowed to see. Before any ranking takes place, every list query Q over a table X is rewritten to cover only those villages:"],
  ["mono", "Q' = Q ∩ { x ∈ X : village(x) ∈ Scope(u) }"],
  ["p", "The order of those two steps is the whole guarantee. Because the restriction is applied before anything is ranked, a record the user may not see is never a candidate at all. Filtering afterwards would leave open the possibility that a very close match slips through; here there is nothing to slip through."],

  ["h2", "C. Deciding Who Qualifies"],

  ["p", "Let R be a resident record, and let a scheme σ carry a set of conditions Cσ = {κ1, …, κn}. Each condition κ returns one of three answers: Pass, Fail, or Unknown. The third is the important one. Unknown means the record simply does not hold the attribute the condition asks about, which is a different thing from holding it and falling short. Where a scheme offers alternative routes to qualify, those routes are grouped: the group passes if any route passes, fails only if every route fails, and is Unknown otherwise. Every condition must pass. Writing Δ(R, σ) for the documents a scheme requires that have not yet been verified, the result is:"],

  ["mono", "Status(R, σ) =  Ineligible,        if some κ(R) = Fail\n             NeedsReview,      if some κ(R) = Unknown, or σ.manual_review\n             MissingDocuments, if all pass and Δ(R,σ) ≠ ∅\n             Eligible,         otherwise"],

  ["p", "Our first version did not look like this. Eligibility was written as a chain of conditional statements keyed on each scheme's identifier, which meant a scheme the chain did not recognise fell through to a bare income test and was reported as though it had been assessed. Moving the rules into a criteria dictionary made adding a scheme an insert rather than a code change, and made the unrecognised case impossible. Reading the actual Government Resolutions also widened the vocabulary well beyond age and income, since almost none of these schemes decide on those two alone: Ramai Awas is restricted by social category, MJPJAY turns on ration-card colour, Saur Krushi Pump on landholding bands, and PMAY-G applies no income test at all.\n\nSome schemes cannot be judged from a resident record at all. The National Family Benefit Scheme, for example, sets an age condition describing the person who died, not the person applying. These are flagged for an officer, and the system says so rather than guessing. This matters because the easy mistake is to treat a missing attribute as a failed one, which quietly refuses benefits to people whose paperwork is merely incomplete. And because the rule is itself the decision, anyone refused can be told exactly which rule refused them [26]."],

  ["algo", {
    title: "Algorithm 1. EligibilityAssessment(R, σ)",
    lines: [
      "1:  failed ← ∅ ;  unknown ← ∅",
      "2:  for each κ ∈ Cσ do",
      "3:      if κ is a disjunctive group then combine members by OR",
      "4:      if the attribute κ needs is absent from R then unknown ← unknown ∪ {κ}",
      "5:      else if R violates κ then failed ← failed ∪ {κ}",
      "6:  if failed ≠ ∅ then return Ineligible(failed)",
      "7:  if unknown ≠ ∅ or manual_review(σ) then return NeedsReview(unknown)",
      "8:  Δ ← RequiredDocs(σ) \\ VerifiedDocs(R)",
      "9:  if Δ ≠ ∅ then return MissingDocuments(Δ)",
      "10: return Eligible",
    ],
  }],

  ["h2", "D. Who Heads a Household"],
  ["p", "Several schemes are written for the head of a household rather than for an individual, which obliges the register to record who that is. The question appears clerical and is not. An earlier version of this system carried a boolean flag on each resident, set wherever the data suggested a relative, and it was consequently true for nine of the ten seeded residents. A household of three had three heads. Worse, the relationship labels were each recorded against whoever had last mentioned that person, so they contradicted one another: a widow's own record showed two men as heads of her household and described one of them as her father."],
  ["p", "The replacement stores one thing on the resident's row, namely how that person is related to the head, with a reserved value marking the head herself. Three properties follow from that single decision.\n\nFirst, a household has exactly one head, and the database holds the rule rather than the application code. A partial unique index over the household identifier, restricted to rows carrying the head value, makes a second head unrepresentable rather than merely rejected."],
  ["p", "Second, nothing in the system elects a head. The first resident recorded in an empty household becomes its head because there is nobody else it could be and nobody for them to be related to; thereafter the head is whoever the household names. Changing the head requires the officer to supply every remaining member's relation to the new one, since each was recorded against the outgoing head and means something different against the successor, a woman whose son becomes head ceasing to be head and becoming mother. The system derives none of those labels, on the principle that a mother's husband is not always her child's father and a register ought to be told rather than left to assume. For the same reason a head may not leave a household while others remain in it."],
  ["p", "Third, relations are stored without gender in them, and the word displayed is worked out from the person's own recorded gender. The row holds the neutral relation; the interface renders son or daughter according to that resident's gender, and the neutral word where the recorded gender is neither. The stored relation and the word shown therefore cannot contradict each other, and the head's gender never enters the calculation at all. The vocabulary stops deliberately short where a word would require knowing which side of a family a relative belongs to, Marathi distinguishing a husband's brother from a wife's brother and a brother's son from a sister's son, distinctions the register does not hold enough to draw. Those relations are recorded as other relative in preference to a guess."],
  ["p", "Headship then enters eligibility as one more three-valued predicate. A resident whose household has no head on record is not thereby not the head. To answer a woman with a refusal because nobody has yet recorded her household would convert a gap in the register into a denial of benefit, which is the same error in a different guise as treating a missing document as a failed condition. The engine returns Unknown and refers the case to an officer, and it does so only while the rest of the rule still holds, so that a resident already failing on a recorded fact is not sent for review over a question whose answer could not change the outcome."],
  ["h2", "E. Finding Records, Following Links, and the Privacy Gate"],

  ["p", "An earlier assistant matched keywords against a short list of conditional branches and returned pre-written paragraphs with the figures substituted in. It could answer nothing its author had not anticipated, and the sources it displayed were decorative rather than real. The failure that decided the redesign was a resident writing that a tap had been dry since Diwali, which shares no word with a record titled as a water supply interruption. Records are therefore compared against a question by meaning rather than by shared words. Both are converted into vectors, and their closeness is measured by the angle between them, the cosine similarity, which is the basis of dense retrieval [27]:"],
  ["mono", "sim(q,k) = (E(q)·E(k)) / (‖E(q)‖ ‖E(k)‖)"],
  ["p", "A record is accepted when its score reaches the threshold τ, set at 0.55. The value was chosen by inspecting scores on this corpus, where genuinely related text sits well above 0.6 and unrelated text near 0.3, leaving 0.55 in the gap between them. A weak match is worse than none, because the model treats whatever it is given as relevant. Each accepted record carries links recorded when the index was built, pointing to the village it belongs to and the works and complaints it relates to, and up to three of those neighbours are added for context, so that one strong match cannot crowd out everything else. Finally, write Personal(f) = 1 for any fact drawn from a single identified resident. The prompt is built only when no such fact is present:"],
  ["mono", "Prompt(A') is constructed  iff  ∀f ∈ A' : Personal(f) = 0"],
  ["p", "When the condition fails, the system answers from the same facts using a template and makes no generation call.\n\nOne qualification belongs here rather than in a footnote. Searching by meaning requires the question itself to be embedded, and that request is served by the same external provider, which makes the question the one piece of text the asker composes and the boundary does not own. A question is therefore compared against the names on the register before it is embedded. The comparison is deliberately conservative. It accepts a full recorded name, in either its Latin or its Devanagari spelling, or the first and last parts of one occurring together, and it declines to treat a lone given name as evidence, since a common first name would divert ordinary questions for no reason. A question that names a resident is answered from the keyword path instead, which makes no external call at all.\n\nWhat this catches is a name, and not every way of identifying a person. Whoever asks after the widowed labourer of fifty-two in ward three has named nobody, and that question will be embedded. The work on quasi-identifiers discussed in Section II is why this cannot be waved away as a corner case, and Section VII returns to the remedy.\n\nThree mechanisms thus enforce the boundary independently, deliberately redundant so that no single omission defeats them: resident records are never indexed, a question naming a resident is screened before it is sent, and a personal fact among the records retrieved stops the answer short of the generation call. A fourth property is regularly mistaken for one of them and is worth separating. That the adjudication was never the model's to make guards no path and blocks no call; it is the architectural decision that makes the three guards affordable, since a verdict computed before any question is asked means that withholding the record costs phrasing rather than the answer. Two of the three guards were added after the fact, and the history is instructive. An earlier indexer did embed resident records, and because excluding them only stops new rows being written, the index had to be rebuilt to clear those already stored. The screen on the question came later still, from tracing the order in which the checks actually ran and finding that the embedding call came first."],

  ["h2", "F. Complaint Intelligence"],

  ["p", "Complaints are sorted by keyword rules, in English and Marathi, into a category, a priority, a department and a request type. The classifier is a rule set and is described as one throughout. The request type matters most: a service request is about something that exists and has failed, and a repair closes it, while a development request is about something that does not exist yet and must become a work. Where the text gives a quantity, as in a request for twenty streetlights, it is read and kept."],

  ["p", "Complaints about the same problem are grouped by rule: same village, ward, category and request type, both still open, and at least one specific term in common. Nothing is merged and no complaint deleted, so thirty residents reporting one dark lane keep thirty complaints, each with its own timeline, pointing at one shared work. Priority rises with the number of distinct residents affected, three raising it one level and five raising it two, stopping below the highest level, which is reserved for danger. What the rule deliberately ignores is who those residents are: ranking by the caste, income or disability of those who filed would put the system's most sensitive fields to work where nobody asked them to be. The count suffices."],

  ["h2", "G. The Development Work Lifecycle"],

  ["p", "Figure 2 traces a work from a resident's request to the asset it leaves. Stages run proposed, verified, approved, budget requested, budget approved, funds received, in progress and completed, with rejected and on hold to the side. No stage may be skipped: a work cannot start before its funds are recorded as received, nor can spending be entered against one that has not started. The sequence follows the planning practice the Gram Panchayat Development Plan already expects of the office [28]. Officer decisions move a work where judgement is required, and those closing a door demand a reason; money entries move it where recording the fact is itself the step, so entering the amount requested is what makes a work budget requested, and the two can never disagree."],

  ["image", { file: "fig3_works.png", widthIn: 3.90, heightIn: 3.95,
    caption: "Fig. 2. The life of a development work, with the point at which each kind of actor intervenes. Stage guards are enforced in the service layer and exercised by 126 tests." }],

  ["p", "Five kinds of entry are recorded against a work, namely estimate, requested, approved, received and spent, each dated and attributed to one of seven funding sources. The source is a label and never a rule: nothing here decides which fund a work must be paid from. Totals are not stored; every figure in the overview is the sum of entries against individual works, computed on request, so the summary cannot disagree with what it summarises. This is budget tracking and not accounting: there are no vouchers, no vendor ledgers and no reconciliation against payment infrastructure, and funds received means an officer recording that money arrived."],

  ["h2", "H. Answering a Query"],

  ["p", "Figure 3 gives the activity diagram for the assistant. Two properties are not visible in it. The second gate precedes the check for model availability, so a personal fact is withheld whether or not a model is configured and the two conditions cannot be confused in the logs. And every exit converges on one return shape carrying an answer, the records it was built from, and a flag naming the path taken, so a client can show the difference between a generated answer and a retrieved one rather than hide it."],

  ["image", { file: "fig2_activity.png", widthIn: 3.30, heightIn: 4.37,
    caption: "Fig. 3. Answering a query. Two gates guard the boundary at different depths. The first runs before anything is sent, so that a question naming a resident is answered from keyword search alone. The second runs after ranking, by which point the question has been embedded, and withholds the generation call rather than every call." }],

  // ══════════════════════════════════════════════════════════════════════════
  ["h1", "IV.  IMPLEMENTATION"],

  ["p", "The service is Python with FastAPI and SQLAlchemy over PostgreSQL, schema changes tracked through Alembic migrations across twenty entities; the client is React with TypeScript, twenty-one screens, bilingual in English and Marathi. Bilingual coverage reaches into the data rather than stopping at the interface: scheme names, categories and the stated reason for an adverse decision each carry Marathi text, so the explanation a resident reads is composed in Marathi rather than translated into it."],

  ["p", "Three choices are worth the reasoning behind them. FastAPI was selected because its dependency injection lets a role and village check be declared on the route signature itself; a route carrying no such declaration is visibly public during review, rather than depending on a condition someone remembered to write inside the handler. No dedicated vector store is used: embeddings are kept as 768-dimension vectors in the existing database and compared in process, which avoids a further service and an extension the managed database does not offer, and which is adequate at the scale of one block. Link following likewise walks relations already present in the relational schema rather than a separate graph database. These last two are deliberate limits rather than claims, and Section VII says what a district would require instead.\n\nThe model version is pinned rather than tracking a floating alias. This followed a failure during development in which a previously working model name was retired and began returning errors, while the health endpoint continued to report the service as available because it checked only that a key was configured. A separate check that makes one real call was added in response. The external model is addressed for two purposes only, generating answers from non-personal facts and computing embeddings. Mapping uses Leaflet over open tiles with no proprietary service [29], and the system is deployed on Render with PostgreSQL managed by Supabase, both defined declaratively so that the deployed configuration matches version control."],

  // ══════════════════════════════════════════════════════════════════════════
  ["h1", "V.  RESULTS AND DISCUSSION"],

  ["h2", "A. Experimental Setup"],

  ["p", "Table 2 records what was tested. Village identifiers, census figures, coordinates and scheme criteria are drawn from published government sources [30], [31] and are real; resident records, complaints and works are synthetic, so that no real resident's income or documents were processed during development. Two benchmarks were written for this evaluation: seventy-one labelled complaints, composed as complaints are written at a counter rather than from the classifier's keyword lists, and twenty-six natural-language questions with relevance judgements over the indexed chunks. Both were authored by the present authors rather than independent annotators, which bounds what they establish."],

  ["table", "TABLE2"],

  ["p", "The protocol was fixed before the figures were taken, and is worth setting down, because several of them would be easy to produce by accident. Relevance judgements for the retrieval set were recorded against the indexed records before any ranking was run, so that the three conditions compared later are scored against a prior judgement rather than against whatever each of them happened to return; the three ran over an identical index and identical questions, differing only in the ranking function. The classifier was evaluated on the whole labelled set, with no division into training and test portions, for the reason that it learns nothing: it is a rule system, so there is no parameter fitted to the data and no held-out set to protect. The adjudication figures are exhaustive rather than sampled, every one of the ten residents assessed against every one of the twenty-nine schemes. Latency was taken on the development machine against a file-backed SQLite database, reported as the mean and population standard deviation of five passes over the full set of pairs for adjudication, two hundred passes over a single complaint for classification and twenty passes for each ranking condition, and it excludes the external provider's own round trip, which dominates the total and is not attributable to the system."],

  ["h2", "B. Deciding Who Qualifies"],

  ["p", "Table 3 reports every adjudication the engine can make on this register: ten residents against twenty-nine schemes, all 290 pairs, none sampled. The distribution is unremarkable in itself, as most residents do not qualify for most schemes, and it would be a poor result if they did. What the table is for is the third row."],

  ["table", "TABLEELIG"],

  ["p", "Those thirty-seven cases are the three-valued design earning its place, and they divide in two. Twenty-five arise because the scheme cannot be decided from a resident record at all, these being the seven schemes whose conditions describe somebody other than the applicant or an event the register does not hold. The remaining twelve arise because the register is silent on an attribute the rule needs, most often a disability assessment or a social category, in a few cases a landholding or a ration card. A two-valued engine would have returned a refusal in each of those twelve. It would have been a confident refusal, it would have carried a reason, and in every case the reason would have been a gap in the Panchayat\'s own paperwork rather than anything about the applicant."],

  ["p", "Eleven of the twenty-nine encoded schemes were then checked against their published descriptions rather than taken on trust, those eleven being the ones carrying the largest benefits or the sharpest thresholds, and the exercise repaid itself three times over. Sanjay Gandhi Niradhar admits a disabled applicant under a family income ceiling of fifty thousand rupees, more than twice its general ceiling, and the encoding did not express it. The National Means-cum-Merit scholarship still carried a ceiling of one hundred and fifty thousand rupees, a figure since revised to three hundred and fifty thousand. The third error was the one that mattered most, because it ran in the direction that wastes an applicant's day. The Indira Gandhi National Disability Pension requires an assessed disability of eighty per cent, where the encoding required forty, so a resident assessed at forty-five would have been told she qualified for a pension she does not. Correcting it moves one pair from Missing Documents to Ineligible, and is the only one of the three that moves Table 3 at all. All three were inserts into a scheme's own criteria and touched no code, which is the claim of Section III-C discharged in the one way that counts.\n\nThe first of them also exposed a defect in the engine. A branch that had failed on a recorded fact but mentioned an unrecorded attribute was being counted as undecided, so that an applicant earning eighty-five thousand rupees was referred to an officer to have a disability certificate looked up that could not have changed the outcome. An alternative is undecided only when nothing in it has actually failed. Every correction reported here carries regression tests in each direction. Two cautions belong beside them. The published sources themselves disagree in places, district portals giving the Niradhar age ceiling variously as sixty-five and as below sixty-five, and where they conflicted the encoding was left as it stood and the conflict recorded rather than resolved by preference. The remaining eighteen schemes have not been read this way, and none of the twenty-nine has been confirmed by an officer who administers it, which is the check that would actually settle them."],

  ["h2", "C. Complaint Classification"],

  ["p", "Table 4 reports the rule-based classifier against the labelled set of seventy-one complaints, which the present authors wrote rather than collected from a counter. Category accuracy is 0.732 on that set, with a macro-F1 of 0.734. The request type, the field on which the whole lifecycle turns, is recovered in seventy of the seventy-one, and quantity extraction succeeds in six of the nine complaints that state a quantity. None of these figures should be read as performance on complaints as residents actually write them. They measure the rules against their own authors' idea of a complaint, and Section V-J returns to what that leaves unestablished."],

  ["table", "TABLE3"],

  ["p", "The error structure is more useful than the headline. Three causes account for nearly all of it. Other behaves as a sink, with perfect recall and precision of 0.400, because every complaint carrying no recognised term lands there. Marathi inflection defeats substring matching: a complaint reading रस्त्यावर मोठे खड्डे is plainly about roads, but the list holds रस्ता and the inflected form does not contain it, so the complaint is routed to Other. Marathi is agglutinative and substring matching is the wrong instrument for it. Third is the keyword trap, where a term belonging to one category appears in a complaint about another, so a road holding water after a shower is read as a water complaint."],

  ["h2", "D. Routing"],

  ["p", "Routing to the responsible function is derived from the category, so it reaches the correct department in the same 52 of 71 cases. This is not an independent result, and it should not be read as one: because the mapping from category to department is fixed, routing accuracy can never exceed category accuracy, and the two figures measure the same decision twice. Reporting it separately is useful only in that it names where the error lands, which is at an officer's desk. The system records whether a classification was automatic, so an officer's correction remains visible and an override rate can be reported once the system is in live use."],

  ["h2", "E. Finding the Right Records"],

  ["p", "Table 5 compares three ways of finding the right records for a question, over the same twenty-six questions and the same permitted pool. Four measures are used, and each answers a plain question. Precision in the top 3 asks what share of the first three results were genuinely relevant, and precision in the top 5 asks the same of the first five. Recall in the top 5 asks how much of the correct material appeared there at all. First-hit rank, known formally as mean reciprocal rank, asks how near the top the first correct record sat: 1.0 means it was always first, 0.5 means it was typically second. The last two columns report how much was found across everything returned, and how many records were handed to the AI."],

  ["p", "Searching by meaning beats searching by keyword on every measure, and does so while sending less to the model: the first correct record moves up the list, from 0.840 to 0.923; more of the top three is relevant, from 0.410 to 0.526; and the answer is built from 3.62 records on average instead of 4.62. The reason is visible in the data. A resident writes that a lane is dark after sunset, and the matching record is filed as a street light fault. The two share no word at all. A keyword search can reach it only by loosening its matching until it starts pulling in records that have nothing to do with the question, which is exactly why its precision is lower."],

  ["table", "TABLE4"],

  ["p", "Following the links appears at first to change nothing, since the top-five figures are identical. That is not a weak result but the wrong place to look. Link following never reorders the top of the list. It takes the records already found, follows the connections recorded when the index was built, such as the village a complaint belongs to or the work that answers it, and adds those at the end, below the first five. Its effect therefore shows only in the last two columns: about five per cent more of the correct material was recovered, at a cost of roughly one extra record per question. Had only the top-five figures been reported, this component would have looked useless and been removed."],

  ["h2", "F. Privacy and Access Control"],

  ["p", "The index built against the live provider contains seventy-nine chunks: twenty-nine from schemes, twenty-three from villages, fifteen from complaints, six from works, five from facilities and one from a Gram Sabha meeting. The number derived from a resident record is zero. Had the index been assembled by embedding every table, all ten resident records and their thirty documents would have been transmitted before any question was asked. Table 6 reports the same twenty-six queries issued under each role."],

  ["table", "TABLE5"],

  ["p", "No query returned a record outside the asker's authority, an unauthorised retrieval rate of zero. Eight further tests cover the screen on the question itself. One substitutes an embedding client that fails if it is called at all, so that a named question reaching the provider would break the build rather than pass quietly; another asserts that an ordinary question still reaches it, so that a screen which had silently disabled search altogether could not be mistaken for a screen that works. The figures also show scoping working as intended rather than merely not failing: an officer of a village holding no records of its own receives 47 chunks, being the schemes and public village facts that are legitimately global, while the officer of the village under study receives 119. Twenty-four regression tests assert the same property on every route that accepts an identifier."],

  ["h2", "G. End-to-End Traceability"],

  ["p", "The clearest evidence for the joined-up workflow is one case followed from end to end. Five residents of ward 2 asked, in English and Marathi, for more streetlights between the market and the temple. The classifier marked these as development requests rather than service complaints and read the quantity from one of them; the grouping rule recognised them as one problem and raised their priority on the number of residents, not on anything about those residents. Table 7 records what followed."],

  ["table", "TABLE6"],

  ["p", "Figure 4 shows the same case as the resident sees it. The complaint carries the work it became, the stages it has passed, the money recorded at each step and the count of units installed. This is the contribution that distinguishes the system from a conversational front end: the resident who asked is shown the sanction, the funds and the progress that followed, without being asked to trust a summary."],

  ["image", { file: "shot_traceability.jpg", widthIn: 4.35, heightIn: 2.92,
    caption: "Fig. 4. A resident's own complaint, showing the work it became, its stage, its ledger and its physical progress. Four other residents are recorded as having reported the same problem." }],

  ["h2", "H. Work Done against Money Spent"],

  ["p", "Because money and units completed are recorded separately, the two can be compared. Table 8 gives both. The gap between them is what matters: a work whose spending has run ahead of its building is not evidence of wrongdoing, and the system does not suggest that it is. It is a condition an officer should look at, and the water tank, eighteen points apart, is the clearest instance."],

  ["table", "TABLE7"],

  ["h2", "I. Privacy Behaviour in Use, and Latency"],

  ["p", "Figure 5 shows the assistant answering a resident's question about her own entitlement. The answer is assembled from records, carries the sources it drew on, and states plainly that her income, category and documents were not sent outside the system and that the eligibility decision was made by a rule engine. The badge is load-bearing rather than decorative: a privacy guarantee nobody can observe is indistinguishable from one that was never implemented."],

  ["image", { file: "shot_privacy.jpg", widthIn: 4.35, heightIn: 2.92,
    caption: "Fig. 5. The assistant answering a question about the asker's own file. The answer is written from the records rather than generated, the sources are listed, and the notice states what was not transmitted. The question itself named nobody, so it was embedded in the ordinary way; what did not leave is the resident's income, category and documents." }],

  ["p", "The deterministic components are inexpensive. Averaged over repeated runs, complaint classification takes 0.016 ms and one eligibility assessment 0.035 ms. Ranking seventy-nine records took 13.9 ms without link following and 11.5 ms with it, with standard deviations of 3.8 and 1.5; the two overlap, so no difference between them should be read into the figures. All are single-workstation measurements taken without a load profile, and are reported only to show that deciding by rule costs nothing worth optimising. The dominant cost in production is the external model call. The design avoids it entirely for a question that names a resident, and avoids the generation half of it whenever the records retrieved are personal."],

  ["h2", "J. Threats to Validity"],

  ["p", "The strongest claim in this paper is bounded in one respect that should be stated rather than left for a reader to find. Resident records are never indexed, no personal fact is placed in a generation prompt, and a question naming a resident is never embedded, all three of which are verified above. The screen on the question, however, recognises names and not descriptions. A question identifying somebody through a combination of ordinary attributes will still be embedded, and in a settlement of a few hundred households such a combination can be quite as particular as a name. The boundary is firm for records and for named queries, and probabilistic for the remainder.\n\nThe benchmarks were authored by the present authors, so they measure the system against its designers' intent and would not capture a disagreement between two offices about what a complaint is. The corpus is small and, at the resident level, synthetic. A generation-level ablation, comparing correctness and groundedness of answers with and without retrieval, needs human judgement of generated text and has not been collected; Table 5 concerns what is placed before the model, not what the model then writes. A language-model baseline for classification was attempted on the same labelled set and abandoned when the daily free-tier generation quota was exhausted after six complaints, so Table 4 stands without that comparison. No real Gram Panchayat has used the system, so no claim is made about service delivery in practice."],

  // ══════════════════════════════════════════════════════════════════════════
  ["h1", "VI.  CONCLUSION"],

  ["p", "E-Panchayat shows how far a Gram Panchayat can go towards a natural-language assistant over its own records without surrendering the records themselves. No resident's file is indexed, none reaches a generation prompt, and a question naming a resident is answered without anything leaving the building at all. The enabling decision is structural rather than technical: because entitlement is settled beforehand by a deterministic engine over published criteria, the model is never asked to reason about a person's circumstances, only to phrase a conclusion already reached, so withholding the record costs phrasing and nothing else. The evaluation in Section V supports that claim on every measure it was able to test. The boundary drawn here is a boundary around records, and Section V-J is exact about where it stops, since a question that describes a resident without naming one is searched like any other."],

  ["p", "Around that boundary the system connects what is usually left disconnected: a complaint is recognised as a request for new work, grouped with others describing the same problem, raised in priority by how many residents are affected and never by who they are, and carried through verification, sanction and funds to the asset it leaves behind, with every step visible to the resident who asked. The pattern generalises. Wherever a consequential outcome is governed by published rules, it can be decided deterministically and a generative model admitted afterwards to explain rather than determine, and a natural-language interface then stops requiring, as its price, the personal data of the people it serves."],

  // ══════════════════════════════════════════════════════════════════════════
  ["h1", "VII.  FUTURE SCOPE"],

  ["p", "The nearest work is evaluative. A larger complaint corpus labelled by serving officers would replace the authors' judgement with the office's, and a generation-level ablation with human assessment of groundedness would close the gap named in Section V-J. Review of the twenty-nine encoded scheme criteria by the officers who administer them daily remains the most significant unvalidated assumption in the work."],

  ["p", "The most valuable change is the smallest. A sentence-embedding model running beside the service would retire the question of what a query discloses rather than merely narrowing it, since nothing would leave the deployment to be screened in the first place. That would close the residual gap identified in Section V-J, where a resident is described rather than named, and would additionally end the system's dependence on an external provider for search.\n\nOn the system, four directions follow directly from the limitations. The Marathi classification failure is mechanical and addressable by morphological stemming or a small learned classifier trained on Panchayat complaints; national language infrastructure [32] may also serve here. Optical character recognition would admit the Government Resolutions that arrive as photographs, which is how they usually arrive. An indexed vector store would carry retrieval from a block to a district, where a linear scan would no longer serve. Integration with DigiLocker and Aadhaar-based verification for authenticated documents [15], [33], and with a messaging gateway, would remove the counter-issued password reset that the absence of a gateway currently requires."],

  ["p", "Further out, voice input matters more here than in most settings, since a resident who cannot type can still speak; predictive maintenance over the asset register would let a Panchayat plan repairs rather than react to them; and deployment in a real office, with a baseline measured beforehand, is the only way the questions left open here can be answered."],
];

// ────────────────────────────────────────────────────────────────────────────
// TABLES
// ────────────────────────────────────────────────────────────────────────────
exports.TABLE1 = {
  caption: "Existing systems and research, and what each leaves for this work to do",
  head: ["Work", "Year", "What it does well", "What it does not do", "What E-Panchayat adds"],
  rows: [
    ["e-GramSwaraj [10]", "2020", "Planning, accounting, work progress, audit and payments for Panchayats nationwide", "No citizen grievance handling; does not decide individual scheme eligibility", "Decides eligibility from the published scheme rules and returns the rule that decided"],
    ["Gram Manchitra [11]", "2019", "GIS planning; assets geo-tagged through the work, with physical and financial progress logged against them", "Planning and monitoring are officer-facing; a citizen complaint is not an input to them", "Takes the resident's complaint as the origin of the work and carries it through to the asset"],
    ["ServicePlus [12]", "2015", "Lets states publish service forms and approval chains online", "Handles the form once someone applies; does not tell them whether to apply", "Reads the complaint, decides its type, and routes it to the responsible function"],
    ["CSC, UMANG, DigiLocker [13], [14], [15]", "2006, 2015", "Help citizens reach services by terminal or phone, and prove documents are genuine", "Give access and proof, but make no decisions", "Uses verified document status as an input to the eligibility check"],
    ["Heeks [16], [17]", "2002", "Shows most e-government projects fail because the design assumes conditions the office does not have", "Explains the failure; does not build a system", "Password reset works over the office counter, because the village has no reliable email or SMS"],
    ["Rudin [9]", "2019", "Argues high-stakes decisions should use models people can read, not black boxes", "A general argument, not a working system", "Welfare rules are already written down, so the system applies the rule instead of predicting"],
    ["Lewis et al. [18]", "2020", "Grounds an AI answer in documents fetched at the time of the question", "Does not ask what is given away by indexing those documents in the first place", "Resident records are never indexed, and a personal fact stops the AI call entirely"],
    ["Edge et al. [19]", "2024", "Follows links between records instead of reading each one alone", "Assumes the whole collection can be sent out for indexing", "Follows the same links, but only within what the user is allowed to see"],
    ["Kisan e-Mitra, for PM-KISAN [20]", "2023", "Answers a beneficiary's own questions about a flagship central scheme, in eleven languages", "Its published materials do not establish a comparable auditable boundary for resident-level records", "States the boundary, enforces it at three points in the source, and measures what crosses it"],
  ],
};

exports.TABLE2 = {
  caption: "Dataset composition. Village and scheme data are real and cited; resident-level data is synthetic.",
  head: ["Data type", "Records", "Provenance"],
  rows: [
    ["Villages in Haveli block (18 with verified coordinates)", "23", "Local Government Directory, Census 2011"],
    ["Welfare schemes with machine-readable criteria", "29", "Published central and state Resolutions"],
    ["Resident records", "10", "Synthetic"],
    ["Households, each with exactly one head", "5", "Synthetic"],
    ["Supporting documents held against residents", "30", "Synthetic"],
    ["Grievances (5 service requests, 10 development requests)", "15", "Synthetic"],
    ["Development works", "6", "Synthetic"],
    ["Budget ledger entries across those works", "20", "Synthetic"],
    ["Grievances linked to a development work", "7", "Synthetic"],
    ["Public facilities", "5", "Synthetic"],
    ["Gram Sabha meetings", "1", "Synthetic"],
    ["Indexed knowledge records", "79", "Derived from the rows above"],
    ["Labelled complaints in the classification benchmark", "71", "Authored for this evaluation"],
    ["Questions in the judged retrieval set", "26", "Authored for this evaluation"],
    ["Automated regression tests", "531", "Project repository"],
  ],
};

exports.TABLEELIG = {
  caption: "Adjudication over all 290 resident and scheme pairs. Every resident was assessed against every scheme; nothing is sampled.",
  head: ["Verdict", "Pairs", "Share", "What the verdict means"],
  rows: [
    ["Ineligible", "180", "62.1%", "A recorded fact fails a stated condition"],
    ["Missing Documents", "66", "22.8%", "Conditions satisfied; a required document is absent or unverified"],
    ["Needs Review", "37", "12.8%", "The engine declines to decide, and says why"],
    ["Eligible", "7", "2.4%", "Conditions satisfied and every required document verified"],
  ],
};

exports.TABLE3 = {
  caption: "Rule-based complaint classification over 71 labelled complaints. Accuracy 0.732, macro-F1 0.734.",
  head: ["Class", "Support", "Precision", "Recall", "F1"],
  rows: [
    ["Water", "17", "0.824", "0.824", "0.824"],
    ["Sanitation", "13", "0.900", "0.692", "0.783"],
    ["Roads", "11", "0.700", "0.636", "0.667"],
    ["Electricity", "13", "1.000", "0.615", "0.762"],
    ["Health", "9", "1.000", "0.667", "0.800"],
    ["Other", "8", "0.400", "1.000", "0.571"],
    ["Request type (service or development)", "71", "", "", "0.986"],
  ],
};

exports.TABLE4 = {
  caption: "Finding the right records for 26 questions over 79 indexed records. Higher is better in every column except the last.",
  head: ["How records are found", "Precision in top 3", "Precision in top 5", "Recall in top 5", "First-hit rank (MRR)", "Found overall", "Records sent to AI"],
  rows: [
    ["Keyword search (TF-IDF)", "0.410", "0.308", "0.865", "0.840", "0.865", "4.62"],
    ["Search by meaning (embeddings)", "0.526", "0.338", "0.904", "0.923", "0.904", "3.62"],
    ["By meaning, then follow links", "0.526", "0.338", "0.904", "0.929", "0.949", "4.58"],
  ],
};

exports.TABLE5 = {
  caption: "Access control. The same 26 queries issued under each role, counting records returned outside the asker's authority.",
  head: ["Role", "Queries", "Records returned", "Within scope", "Outside scope"],
  rows: [
    ["Citizen", "26", "106", "106", "0"],
    ["Officer, own village", "26", "119", "119", "0"],
    ["Officer, neighbouring village", "26", "47", "47", "0"],
    ["Block administrator", "26", "123", "123", "0"],
  ],
};

exports.TABLE6 = {
  caption: "End-to-end case: twenty streetlights, Market Road to Vitthal temple, ward 2",
  head: ["Stage", "Record"],
  rows: [
    ["Residents reporting the same problem", "5 complaints, 5 distinct residents"],
    ["Classification", "Development request; quantity 20 read from the text"],
    ["Priority after grouping", "High, raised on resident count alone"],
    ["Verified, then approved", "Officer decision, recorded with reason"],
    ["Estimate and amount requested", "Rs 4,00,000"],
    ["Budget approved", "Rs 3,50,000 (Central Finance Commission grant)"],
    ["Funds received", "Rs 3,50,000"],
    ["Spent to date", "Rs 2,80,000 across two entries"],
    ["Physical progress", "14 of 20 installed (70%)"],
    ["Financial progress", "80%"],
    ["Asset type on completion", "Streetlight, added to the register and the map"],
  ],
};

exports.TABLE7 = {
  caption: "Physical against financial progress. Variance is financial minus physical; a positive gap is a condition for review, not a finding of wrongdoing.",
  head: ["Work", "Physical", "Financial", "Variance"],
  rows: [
    ["Water tank and pipeline", "45%", "63%", "+18"],
    ["20 streetlights, Market Road", "70%", "80%", "+10"],
    ["School boundary wall and classroom", "90%", "97%", "+7"],
    ["Village concrete road", "68%", "72%", "+4"],
    ["Gram Panchayat digital centre", "100%", "99%", "-1"],
    ["3 public water tap stands", "0%", "0%", "0"],
  ],
};

exports.ACK = [
  "The authors thank Prof. Jyoti Gavhane for her supervision, and the faculty of the School of Computing, MIT ADT University, for reviewing the design at several stages. Village-level administrative data is drawn from published Government of India sources and from OpenStreetMap, and the scheme criteria from published central and Maharashtra state Government Resolutions. All resident-level data used in development and evaluation is synthetic.",
];

exports.REFERENCES = [
  "Government of India, “The Constitution of India, Eleventh Schedule (Article 243G),” Ministry of Law and Justice. [Online]. Available: https://legislative.gov.in/constitution-of-india Accessed: Oct. 9, 2026.",
  "Ministry of Rural Development, “Socio Economic and Caste Census 2011,” Government of India. [Online]. Available: https://rural.gov.in Accessed: Oct. 9, 2026.",
  "Department of Social Justice and Special Assistance, “Sanjay Gandhi Niradhar Anudan Yojana,” Government of Maharashtra. [Online]. Available: https://sjsa.maharashtra.gov.in Accessed: Oct. 9, 2026.",
  "Ministry of Rural Development, “Pradhan Mantri Awaas Yojana (Gramin),” Government of India. [Online]. Available: https://pmayg.gov.in Accessed: Oct. 9, 2026.",
  "Department of Drinking Water and Sanitation, “Swachh Bharat Mission (Gramin),” Government of India. [Online]. Available: https://swachhbharatmission.gov.in Accessed: Oct. 9, 2026.",
  "Public Health Department, “Mahatma Jyotirao Phule Jan Arogya Yojana,” Government of Maharashtra. [Online]. Available: https://phd.maharashtra.gov.in Accessed: Oct. 9, 2026.",
  "Z. Ji et al., “Survey of hallucination in natural language generation,” ACM Computing Surveys, vol. 55, no. 12, pp. 1–38, 2023.",
  "N. Carlini et al., “Extracting training data from large language models,” in Proc. 30th USENIX Security Symposium, 2021, pp. 2633–2650.",
  "C. Rudin, “Stop explaining black box machine learning models for high stakes decisions and use interpretable models instead,” Nature Machine Intelligence, vol. 1, pp. 206–215, 2019.",
  "Ministry of Panchayati Raj, “e-GramSwaraj: work based accounting application for Panchayati Raj,” Government of India. [Online]. Available: https://egramswaraj.gov.in Accessed: Oct. 9, 2026.",
  "Ministry of Panchayati Raj, “Gram Manchitra: spatial planning application for Gram Panchayats,” Government of India. [Online]. Available: https://grammanchitra.gov.in Accessed: Oct. 9, 2026.",
  "National Informatics Centre, “ServicePlus: metadata-based e-service delivery framework,” Government of India. [Online]. Available: https://serviceonline.gov.in Accessed: Oct. 9, 2026.",
  "Ministry of Electronics and Information Technology, “Common Services Centres scheme,” Government of India. [Online]. Available: https://www.csc.gov.in Accessed: Oct. 9, 2026.",
  "Ministry of Electronics and Information Technology, “UMANG: unified mobile application for new-age governance,” Government of India. [Online]. Available: https://web.umang.gov.in Accessed: Oct. 9, 2026.",
  "Ministry of Electronics and Information Technology, “DigiLocker,” Government of India. [Online]. Available: https://www.digilocker.gov.in Accessed: Oct. 9, 2026.",
  "R. Heeks, “Information systems and developing countries: failure, success, and local improvisations,” The Information Society, vol. 18, no. 2, pp. 101–112, 2002.",
  "R. Heeks, “Most eGovernment-for-development projects fail: how can risks be reduced?” iGovernment Working Paper no. 14, University of Manchester, 2003.",
  "P. Lewis et al., “Retrieval-augmented generation for knowledge-intensive NLP tasks,” in Advances in Neural Information Processing Systems, vol. 33, 2020, pp. 9459–9474.",
  "D. Edge et al., “From local to global: a Graph RAG approach to query-focused summarization,” arXiv:2404.16130, 2024.",
  "Ministry of Agriculture and Farmers’ Welfare, “Kisan e-Mitra: AI assistant for the PM-KISAN scheme,” Government of India. Press Information Bureau release 1959461, Sep. 21, 2023. [Online]. Available: https://pib.gov.in/PressReleasePage.aspx?PRID=1959461 Accessed: Oct. 9, 2026.",
  "R. Kumar and M. L. Best, “Impact and sustainability of e-government services in developing countries: lessons learned from Tamil Nadu, India,” The Information Society, vol. 22, no. 1, pp. 1–12, 2006.",
  "S. Madon, “Evaluating the developmental impact of e-governance initiatives: an exploratory framework,” Electronic Journal of Information Systems in Developing Countries, vol. 20, no. 5, pp. 1–13, 2005.",
  "V. Venkatesh and F. D. Davis, “A theoretical extension of the technology acceptance model: four longitudinal field studies,” Management Science, vol. 46, no. 2, pp. 186–204, 2000.",
  "L. Sweeney, “k-anonymity: a model for protecting privacy,” Int. J. Uncertainty, Fuzziness and Knowledge-Based Systems, vol. 10, no. 5, pp. 557–570, 2002.",
  "A. Narayanan and V. Shmatikov, “Robust de-anonymization of large sparse datasets,” in Proc. IEEE Symp. Security and Privacy, 2008, pp. 111–125.",
  "B. Goodman and S. Flaxman, “European Union regulations on algorithmic decision-making and a right to explanation,” AI Magazine, vol. 38, no. 3, pp. 50–57, 2017.",
  "V. Karpukhin et al., “Dense passage retrieval for open-domain question answering,” in Proc. Conf. Empirical Methods in Natural Language Processing (EMNLP), 2020, pp. 6769–6781.",
  "Ministry of Panchayati Raj, “People’s Plan Campaign and Gram Panchayat Development Plan,” Government of India. [Online]. Available: https://panchayat.gov.in Accessed: Oct. 9, 2026.",
  "OpenStreetMap contributors, “OpenStreetMap.” [Online]. Available: https://www.openstreetmap.org Accessed: Oct. 9, 2026.",
  "Ministry of Panchayati Raj, “Local Government Directory,” Government of India. [Online]. Available: https://lgdirectory.gov.in Accessed: Oct. 9, 2026.",
  "Office of the Registrar General and Census Commissioner, “Census of India 2011,” Government of India. [Online]. Available: https://censusindia.gov.in Accessed: Oct. 9, 2026.",
  "Ministry of Electronics and Information Technology, “Bhashini: National Language Translation Mission,” Government of India. [Online]. Available: https://bhashini.gov.in Accessed: Oct. 9, 2026.",
  "Unique Identification Authority of India, “Aadhaar,” Government of India. [Online]. Available: https://uidai.gov.in Accessed: Oct. 9, 2026.",
];
