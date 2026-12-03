# Phase P7e — Requirements

Source: the captain's list for behind the server, from the roadmap review after P7d:

- Release: no goals.
- Trophy pose: racket on the hitting side or body; hitting elbow behind the body, about 90 degrees between elbow and torso.
- Racket drop: toss height, toss location (left/right), depth of the racket drop, thoracic extension.
- Contact: shoulder angle at contact (the server should be turned sideways).
- Toss left/right range: "something like above the eyes to above the hitting shoulder".

Requirements:

1. The Set Goal goal list is per recording angle; the picker shows only the chosen angle's goals. The nine open-side goals are unchanged.
2. Step zero: the toss-ball pick reads the real ball at racket drop on all 18 labeled behind-server serves.
3. Behind-server goals exist as rules in `rules.json` with spoken cues that say left and right, never "in front".
4. The angle picker is shown for Set Goal; the angle is sent with every chunk (`view` on `/v1/goal/session/chunk`), saved on the Set Goal session, and shown on the results and history.
5. Lite and the open-side goals are untouched.
6. Gate: `scripts/verify.sh backend` and `ios`; the behind-server rules pass on the 18 labeled good serves; one on-court iPhone session (Set Goal from behind, plus an Assessment from each angle).
