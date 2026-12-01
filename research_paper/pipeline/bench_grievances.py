# -*- coding: utf-8 -*-
"""A labelled benchmark of Gram Panchayat complaints.

Written as complaints would plausibly be written at a counter, not assembled
from the classifier's keyword lists, so that the measurement is a test and not
a restatement. Deliberately included: complaints carrying no category keyword
at all, complaints carrying a keyword belonging to the wrong category,
code-mixed Marathi and English, and development requests phrased as grievances.

Each item is (title, description, category, request_type, quantity_or_None).
Labels record what a Panchayat office would reasonably take the complaint to be.
"""

CORPUS = [
    # ── Water: plain ────────────────────────────────────────────────────────
    ("No water in the taps since Monday", "The taps in our lane have been dry since Monday morning and the tanker has not come.", "Water", "service", None),
    ("Pipeline burst near the dairy", "A pipeline burst near the dairy and water has been running down the road all night.", "Water", "service", None),
    ("Borewell handle broken", "The handle of the borewell at the chowk has snapped and nobody can draw water.", "Water", "service", None),
    ("नळाला पाणी येत नाही", "गेले चार दिवस नळाला अजिबात पाणी आलेले नाही. कृपया लक्ष द्यावे.", "Water", "service", None),
    ("Water smells foul", "The water coming from the tap has a foul smell and two children in the house have been unwell.", "Water", "service", None),
    # Water, no obvious keyword
    ("Nothing comes out of the connection", "For a week now nothing at all comes out of the household connection in our ward.", "Water", "service", None),
    # Water, development
    ("We need a new overhead tank for the wadi", "The wadi has no storage of its own and depends on the main village. A new overhead tank should be sanctioned.", "Water", "development", None),
    ("Request for 12 new hand pumps", "The eastern settlement has no reliable source. Please sanction 12 new hand pumps across the settlement.", "Water", "development", 12),

    # ── Electricity and lighting ────────────────────────────────────────────
    ("Streetlight near the school is off", "The streetlight outside the primary school has not come on for the last two weeks.", "Electricity", "service", None),
    ("Transformer sparking", "The transformer near the bus stop sparks loudly every evening and people are afraid to pass it.", "Electricity", "service", None),
    ("पथदिवा बंद आहे", "आमच्या गल्लीतील पथदिवा गेले दोन आठवडे बंद आहे.", "Electricity", "service", None),
    ("Pole leaning dangerously", "The electricity pole behind the temple is leaning and the wires hang low over the path.", "Electricity", "service", None),
    ("Need 20 more streetlights on the temple road", "The stretch to the temple has only four poles and is dark after sunset. Please install 20 additional streetlights.", "Electricity", "development", 20),
    ("Request for street lighting in the new colony", "The new colony has no lighting at all. Lighting should be provided before the monsoon.", "Electricity", "development", None),
    ("आणखी १५ पथदिवे बसवावेत", "शाळेपासून स्मशानभूमीपर्यंतच्या रस्त्यावर आणखी १५ पथदिवे बसवावेत अशी विनंती आहे.", "Electricity", "development", 15),

    # ── Roads ───────────────────────────────────────────────────────────────
    ("Potholes on the approach road", "The approach road has deep potholes and two-wheelers have fallen there twice this month.", "Roads", "service", None),
    ("Culvert slab cracked", "The slab over the culvert on the way to the fields has cracked right through.", "Roads", "service", None),
    ("रस्त्यावर मोठे खड्डे", "मुख्य रस्त्यावर मोठे खड्डे पडले आहेत, वाहने चालवणे कठीण झाले आहे.", "Roads", "service", None),
    ("Request to concretise the lane", "Our lane turns to mud every monsoon. We request that it be concretised.", "Roads", "development", None),
    ("New internal road for the settlement", "The settlement behind the school has no made-up road at all and an internal road should be sanctioned.", "Roads", "development", None),

    # ── Sanitation ──────────────────────────────────────────────────────────
    ("Drain is blocked and overflowing", "The drain beside our house is blocked and overflowing onto the path.", "Sanitation", "service", None),
    ("Garbage not collected for ten days", "The garbage from our ward has not been collected for ten days and dogs have scattered it.", "Sanitation", "service", None),
    ("गटार तुंबले आहे", "आमच्या भागातील गटार तुंबले असून दुर्गंधी पसरली आहे.", "Sanitation", "service", None),
    ("Public toilet door broken", "The door of the public toilet near the market is broken and it cannot be used by women.", "Sanitation", "service", None),
    ("Request for a new community toilet block", "The settlement has no toilet block of its own. We request that one be sanctioned.", "Sanitation", "development", None),
    ("Need 6 new dustbins in the market", "The market has no bins at all. Please provide 6 dustbins at the market.", "Sanitation", "development", 6),

    # ── Health ──────────────────────────────────────────────────────────────
    ("Anganwadi has no medicines", "The anganwadi has run out of basic medicines and the helper says none have come this month.", "Health", "service", None),
    ("Doctor does not attend the sub-centre", "The doctor has not attended the sub-centre on the scheduled days for three weeks.", "Health", "service", None),
    ("दवाखान्यात औषधे नाहीत", "प्राथमिक आरोग्य केंद्रात गेल्या महिन्यापासून औषधांचा तुटवडा आहे.", "Health", "service", None),
    ("Fever cases rising in the ward", "Several households in the ward have fever and we request that a health camp be held.", "Health", "service", None),
    ("Request for a sub-centre in the wadi", "The wadi is six kilometres from the nearest centre. A sub-centre should be sanctioned here.", "Health", "development", None),

    # ── Deliberately hard: misleading keyword, true category differs ─────────
    # "water" appears but the complaint is about the road surface
    ("Road holds water after every shower", "After every shower the road surface holds water because it has sunk in the middle, and the tar has come off.", "Roads", "service", None),
    # "light" appears but the complaint is about the anganwadi building
    ("Anganwadi room has no light or fan", "The anganwadi room is dark and airless. The building needs repair before children can sit there.", "Health", "service", None),
    # "drain" appears but the request is a new road-side drain, a development ask
    ("New side drain along the main road", "The main road has no side drain and water enters houses. A side drain should be constructed.", "Sanitation", "development", None),
    # "pole" appears but it is a road obstruction complaint
    ("Fallen pole blocking the lane", "A pole has fallen across the lane after the storm and nobody can bring a vehicle through.", "Electricity", "service", None),

    # ── Deliberately hard: no category keyword at all ───────────────────────
    ("Nothing has been done about our application", "We submitted an application two months ago and have heard nothing since.", "Other", "service", None),
    ("Certificate not issued", "I applied for a certificate and have visited the office four times without result.", "Other", "service", None),
    ("Stray cattle on the premises", "Stray cattle gather on the premises every evening and nobody drives them away.", "Other", "service", None),

    # ── Critical safety wording, should escalate ────────────────────────────
    ("Sewage mixing into the drinking line", "Sewage appears to be mixing into the drinking water line and people are falling ill.", "Water", "service", None),
    ("Live wire hanging over the path", "A live wire is hanging low over the path where children walk to school.", "Electricity", "service", None),
    ("Compound wall about to collapse", "The compound wall of the school has cracked and may collapse on the children.", "Other", "service", None),

    # ── Quantity phrasing variants ──────────────────────────────────────────
    ("Install four more taps at the chowk", "Four more public taps should be installed at the chowk so queues are shorter.", "Water", "development", 4),
    ("Two additional culverts required", "Two additional culverts are required on the field road before the monsoon.", "Roads", "development", 2),
    ("We want 30 new streetlight poles", "Thirty new streetlight poles are needed along the ring road.", "Electricity", "development", 30),
    ("Provide 10 dustbins", "Please provide 10 dustbins for the main street.", "Sanitation", "development", 10),

    # ── More service complaints, varied phrasing ────────────────────────────
    ("Tap running continuously and wasting water", "The public tap near the bus stop cannot be closed and runs day and night.", "Water", "service", None),
    ("Street is dark near the crematorium", "The approach to the crematorium is completely unlit and families return in the dark.", "Electricity", "service", None),
    ("Footpath slabs missing", "Several slabs on the footpath near the market are missing and people trip at night.", "Roads", "service", None),
    ("Waste dumped behind the school", "Households have begun dumping waste on the open plot behind the school.", "Sanitation", "service", None),
    ("Ambulance did not arrive", "An ambulance was called for a delivery case and did not arrive for three hours.", "Health", "service", None),
    ("Water supply only on alternate days", "Supply has been reduced to alternate days without any notice to the ward.", "Water", "service", None),
    ("Bus shelter roof blown off", "The roof of the bus shelter was blown off in the storm and has not been replaced.", "Other", "service", None),
    ("Drain water entering the house", "Drain water enters our house whenever it rains because the drain is higher than the floor.", "Sanitation", "service", None),
    ("Handpump water is muddy", "The water from the handpump has turned muddy since the rains began.", "Water", "service", None),
    ("No power for two days in the wadi", "The wadi has had no power for two days and nobody has come to look at it.", "Electricity", "service", None),
    ("School road unusable for buses", "The road to the school is so broken that the school bus has stopped coming.", "Roads", "service", None),
    ("Toilet block has no water connection", "The toilet block was built but has no water connection, so it is locked.", "Sanitation", "service", None),
    ("Vaccination session not held", "The monthly vaccination session was not held in our ward this month.", "Health", "service", None),
    ("पाण्याची टाकी गळते", "गावातील पाण्याची टाकी गळत असून बरेच पाणी वाया जात आहे.", "Water", "service", None),
    ("कचरा उचलला जात नाही", "आमच्या प्रभागातील कचरा आठवडाभर उचलला गेलेला नाही.", "Sanitation", "service", None),
    ("रस्त्यावरील दिवे बंद", "मुख्य रस्त्यावरील सर्व दिवे गेल्या आठवड्यापासून बंद आहेत.", "Electricity", "service", None),

    # ── More development requests ───────────────────────────────────────────
    ("Request for a community hall", "The ward has nowhere to hold meetings or functions. A community hall should be sanctioned.", "Other", "development", None),
    ("Construct a retaining wall near the stream", "The bank near the stream washes away each monsoon and a retaining wall is needed.", "Other", "development", None),
    ("Extend the water line to the new houses", "The new houses at the edge of the ward are not on the water line and it should be extended.", "Water", "development", None),
    ("Build a covered drain on the market lane", "The open drain on the market lane should be covered for hygiene.", "Sanitation", "development", None),
    ("New approach road to the burial ground", "There is no made-up approach to the burial ground and one should be constructed.", "Roads", "development", None),
    ("Request for a health sub-centre building", "The sub-centre runs from a rented room. A building should be sanctioned for it.", "Health", "development", None),
    ("समाजमंदिर बांधावे", "प्रभागात बैठकीसाठी जागा नाही, समाजमंदिर बांधण्यात यावे.", "Other", "development", None),
    ("आणखी चार नळ जोडणी हव्यात", "नवीन घरांसाठी आणखी चार नळ जोडणी देण्यात याव्यात.", "Water", "development", 4),

    # ── Ambiguous between repair and new work, labelled by dominant reading ──
    ("Repair or replace the broken culvert", "The culvert has broken again after repairs last year and may need replacing.", "Roads", "service", None),
    ("Old pipeline needs replacing", "The pipeline in our lane is old and bursts repeatedly; it should be replaced.", "Water", "service", None),
]
