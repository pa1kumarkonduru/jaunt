Hi Prathap,

\
Thank you for your interest in exploring an opportunity with **Jaunt**.

At Jaunt, we're building an experience-driven pedestrian navigation platform designed to make walking through cities more intelligent, reliable, and contextual.

One fundamental challenge in pedestrian navigation is accurately understanding where someone is walking and how accurately we can suggest navigation cues to that person, particularly in complex urban environments.

As part of our evaluation, we'd like you to investigate and solve a real-world problem related to location intelligence.

This assignment assesses your **research ability, algorithmic reasoning, engineering judgment, architectural decisions, and ability to deliver and validate a working solution.**

\
**Assignment:** Reliable Pedestrian Map Matching Under Noisy GPS Conditions

**Submission Date:** **27-Nov-2026**\
**AI tools:** Fully allowed and encouraged



**1. The Problem**

Imagine someone walking through Manhattan using turn-by-turn navigation.

Their smartphone continuously reports their location, but GPS readings are not always accurate.

In dense urban environments, several problems occur:

- GPS signals reflect off tall buildings, causing location errors.
- Position readings can jump between streets.
- A walking trace may appear to pass through buildings.
- GPS signals may temporarily disappear indoors, beneath structures, or underground.
- Motion-sensor-based position estimates can drift over time.
- Someone walking along a straight road may appear to zigzag unpredictably.

These errors create a serious challenge for pedestrian navigation.

If the system doesn't know where the traveler actually is, it cannot reliably determine when to announce a turn, how far along the route they have progressed, or whether they have taken a wrong turn.

**Your challenge:** Design and build a working prototype that converts a noisy location trace into a reliable path matched against the actual pedestrian walking network.

The solution should also determine the traveler's progress along their intended route and communicate the confidence of its estimates.

**2. Expected Outcome**

Build a self-contained application that accepts raw GPS location data and produces a corrected walking trace.

Given a sequence of location readings, your system should return:

**A. Map-matched path**

A corrected polyline aligned with a real OpenStreetMap pedestrian walking network, including matched locations for the individual readings.

**B. Confidence estimation**

An indication of how reliable the match is.

The system should behave sensibly when observations are insufficient or uncertainty is high, rather than forcing an incorrect location.

**C. Along-route progress**

An estimate of how far the pedestrian has traveled along the intended route.

This should remain stable under normal GPS jitter while accounting for genuine backtracking.

**D. Visual comparison**

A representation of the raw GPS trace and the corrected path, making the improvement easy to evaluate.

**Important:** Your solution must be validated using at least one genuinely noisy GPS recording captured in the real world, not exclusively synthetic data.

**3. Part One — Research and Investigation**

Investigate the underlying problem before selecting an implementation.

**Map-matching algorithms**

Explore approaches such as:

- Nearest-edge or nearest-road snapping
- Hidden Markov Models (HMM) and Viterbi-based matching
- Particle filters or other probabilistic methods

Explain the advantages and limitations of the approaches you consider.

**GPS reliability**

Investigate how location accuracy, sampling intervals, missing observations, and motion-sensor drift affect map matching.

Consider how a system should respond to:

- Temporarily missing GPS data
- Large sudden position jumps
- Poor reported location accuracy
- Irregular sampling intervals

**Pedestrian networks**

Investigate how to obtain and represent walkable paths from OpenStreetMap.

Consider the quality and completeness of sidewalk, crossing, and pedestrian-network data.

**Route progress**



- Research how to determine actual progress along a route.
- Explain why simply measuring the distance to the nearest point on a route is insufficient in some situations.
- Document your sources, assumptions, and the limitations of the information you use.



**4. Part Two — Architecture and Technical Decisions**

Design an approach and explain your reasoning.

Your design should address:

**1. Matching algorithm**

How do you identify the most plausible position on the pedestrian network from a noisy GPS observation?

**2. Temporal consistency**

How do you use a sequence of observations to avoid unrealistic jumps between nearby roads?

**3. Missing observations**

What happens when GPS disappears temporarily?

**4. U-turns and backtracking**

How do you distinguish real movement in the opposite direction from inaccurate GPS readings?

**5. Route progress**

How do you calculate how far someone has progressed along a planned route?

How do you prevent incorrect backward progress caused by jitter while still detecting genuine backtracking?

**6. Confidence and uncertainty**

How do you estimate confidence in a match?

What should the system return when confidence falls below an acceptable threshold?

**7. Performance and limitations**

What are the accuracy, complexity, and runtime trade-offs of your approach?

You may use established libraries, routing engines, or other appropriate tools.

We care about the soundness of your decisions and the limitations you recognize, rather than whether you implement every algorithm from scratch.

**5. Part Three — Build a Working Prototype**

Deliver a locally runnable application.

**A. Dockerized application**

Your solution should start with:

docker compose up

Include the API and necessary local geographic data.

Use a small OSM extract or prebuilt pedestrian graph so the system starts without a large external data-processing job.

**B. Working HTTP API**

Implement an API that accepts a sequence of GPS observations.

Each observation should include:

- Latitude and longitude
- Timestamp
- Reported accuracy, where available

Optional inputs may include heading, step information, or other available sensor data.

Your design should also explain how the intended route is supplied or represented when calculating along-route progress.

The API must return:

- Matched walking polyline
- Matched location for each GPS observation
- Confidence information
- Estimated progress along the intended walking route

**C. Visual comparison**

Build a lightweight map interface or provide GeoJSON that makes it easy to compare:

- Original noisy GPS trace
- Corrected map-matched path
- Estimated progress

A simple visualization is sufficient.

**D. Real geographic data**

Use the actual OSM pedestrian walking network rather than artificial geometry.

Your implementation must apply reusable matching logic, not simply return predefined corrected routes.

**6. Part Four — Real-World Validation**

This section is particularly important.

**Capture at least one real GPS trace yourself.**

Walk a known route using a smartphone with a GPS-logging application.

Choose a dense urban environment where location errors are likely. Export the recording in GPX, CSV, or another documented format.

Use this recording as your primary validation case.

Because you know the route you actually walked, compare the corrected output against that known path.

Quantify the improvement using appropriate metrics, such as:

- Distance between recorded positions and the known walking path
- Deviation of the corrected trace from the known path
- Percentage of observations correctly matched
- Incorrect jumps between streets or route sections

Clearly explain what each metric measures and its limitations.

**7. Part Five — Edge Cases and Failure Analysis**

Test at least 4–5 scenarios, including:  (prefer new york data) 

1. Your real recorded GPS trace.
2. Missing GPS observations or a simulated tunnel.
3. A genuine U-turn or backtrack.
4. A stretch of highly inaccurate location readings.
5. A trace that genuinely moves away from the expected walking network.

Synthetic test data is acceptable for the edge cases, but it cannot replace real-world validation.

Identify and investigate failures.

For example:

- The path incorrectly snaps to a parallel street.
- Progress jumps backward or forward unexpectedly.
- The matcher continues reporting high confidence despite poor observations.
- The system fails to recover after a location-data gap.

Fix at least one meaningful issue.

Explain what was wrong, how you diagnosed it, and how the solution improved.

**8. Submission Requirements**

Please share:

**1. GitHub repository or equivalent code repository**

Include source code, Docker configuration, data dependencies, and necessary configuration.

**2. README**

Explain setup, API usage with example curl requests, and how to view the raw and corrected traces.

**3. Short demo recording**

Demonstrate the API, map matching, and visible difference between the original GPS trace and the corrected walking path.

**4. Engineering write-up (1–2 pages)**

Cover:

- Problem understanding and assumptions
- Research findings
- Algorithm selection and alternatives
- Architecture and trade-offs
- Validation methodology
- Failure analysis and remaining limitations

**5. Real GPS dataset and validation results**

Include your original GPS recording and the evidence supporting your improvement claims.

Provide the actual metrics and enough information to reproduce the validation.

**6. AI-assisted development notes**

Describe three meaningful examples of AI helping your work, and at least one instance where an AI-generated answer or suggestion was inaccurate and how you identified it.

**7. Production perspective**

Explain how you would extend the prototype into a production navigation system.

Consider:

- Scalability and performance
- Accuracy across different cities and devices
- Handling real-time location streams
- Monitoring and measuring matching accuracy
- Reliability under uncertain or missing GPS readings

**9. What We Will Evaluate**

We are particularly interested in:

- Depth of problem understanding
- Algorithmic reasoning and technical judgment
- Architecture and trade-off decisions
- Correctness of the working solution
- Quality of real-world validation
- Handling of challenging edge cases
- Honest analysis of failures
- Ability to document and explain technical decisions

**A working system with sound reasoning and measurable evidence is more valuable to us than an impressive-looking demo without reliable results.**

AI assistance is encouraged. We want to see how effectively you use available tools while retaining ownership of your engineering decisions.

Please make reasonable assumptions where necessary and document them.

We look forward to reviewing your approach.