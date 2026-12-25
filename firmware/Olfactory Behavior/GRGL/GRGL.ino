/*  Author: Chase Johnston
    THE olfactory behaviour task: one sketch for every profile the lab runs.

    Compiled in, from the generated headers: the trial table, pins, strobe codes, ramp rows and
    selector. Sent at START, on SET lines confirmed by CRC: every timing, penalty, reward, weight
    and threshold.

    Only the session policy objects and setup/loop live here; the trial runner is in
    BehaviorBox.h. */

#include "TaskPins.h"    // GENERATED: pins, strobes, counts, selection mode. Must precede BehaviorBox.h.
#include <BehaviorBox.h> // the trial runner, TaskParams, the policy classes
#include "TaskTrials.h"  // GENERATED: kTrials[] / kTrialCount. Needs TrialType.

/* ======== Session wiring ======== */
int currentTrial = 0;         // # of trials advanced this session
bool sessionComplete = false; // Session start / end guard

TaskParams params; // every tunable, filled from the SET lines (BehaviorBox.h)
TrialClock clock;  // trial timestamps

/* recordEvent -> emitStrobe (BehaviorBox.h) bound to this sketch's clock. */
void recordEvent(int eventCode) { emitStrobe(clock, eventCode); }

/* ===== Session policy (BehaviorBox.h) =====
   Constructed long before START arrives, so each adopts the run's parameters in configure(). */
#if BOX_SELECTION_MODE == BOX_SELECT_WEIGHTED
WeightedAntiBiasSelector selector(kTrials, kTrialCount);
#else
AntiBiasSelector selector(kTrials, kTrialCount);
#endif
AbstentionPenalty abstention;
CorrectionPolicy correction;
TrialPolicy policy; // the three, handed to the shared runner

const TrialType *currentTrialPtr = nullptr; // re-selected only when we advance

#if BOX_SELECTION_MODE == BOX_SELECT_POOL
/* The whole sequence is drawn at START; numTrials is clamped to this array. */
const int MAX_TRIALS = 1000;
TrialWeight pool[BOX_MAX_TRIAL_TYPES];
const TrialType *trials[MAX_TRIALS];
#endif

/* Housekeeping for starting a new experiment session */
void beginNewSession()
{
  clock.beginSession(); // Initialize clock on rising edge
  sessionComplete = false;
  currentTrial = 0;
  recordEvent(BF_START_SESSION); // Mark start
}

/* Housekeeping for ending the current experiment session */
void endCurrentSession()
{
  shutdownHardware();
  sessionComplete = true;
  recordEvent(BF_END_SESSION);
}

void setup()
{
  initBoxHardware(); // configure every box pin + land all outputs LOW

  sessionComplete = true;
  Serial.begin(BOX_BAUD_RATE);

  /*  The host opened the port, which reset the board. Announce READY, answer its SET lines, and block
        until START. A bare START keeps TaskParams' defaults, for a hand-typed console session. */
  digitalWrite(trialLight, HIGH); // Light on == armed, waiting for GO
  delay(50);                      // Let the post-reset serial settle
  announceReady();                // INTERP=<n>, then READY

  awaitStart(params); // SET lines answered, then START SEED=<n>: fills params

  applyRewardTimes(params, kTrials, kTrialCount);

  selector.configure(params);
  abstention.configure(params);
  correction.configure(params.correctionLeft, params.correctionRight);
  policy.selector = &selector;
  policy.abstention = &abstention;
  policy.correction = &correction;

  // Before anything draws a random number.
  beginSessionRng(params);

#if BOX_SELECTION_MODE == BOX_SELECT_POOL
  if (params.numTrials > MAX_TRIALS)
    params.numTrials = MAX_TRIALS; // trials[] is a fixed allocation
  for (int i = 0; i < kTrialCount; i++)
    pool[i] = TrialWeight(kTrials[i], params.poolWeights[i]);
  generateTrials(trials, params.numTrials, params.blockSize, pool, kTrialCount);
#endif

  // The "armed" light going out. No strobe: the clock is stamped on the next line.
  digitalWrite(trialLight, LOW);
  beginNewSession(); // Start session! (stamps t=0, fires BF_START_SESSION)
}

void loop()
{
  if (sessionComplete)
    return;

  /* Checked between trials only, so a STOP never truncates one. */
  if (checkForStop())
  {
    endCurrentSession();
    return;
  }

  /* Header, timeline and one outcome, footer: stream grammar 2 (BoxStrobes.h). */
#if BOX_SELECTION_MODE == BOX_SELECT_POOL
  /* No policy: a pool task has no bias estimate, escalation or correction budget. */
  const TrialType &trial = *trials[currentTrial];
  emitTrialHeader(clock, trial);
  bool advanced = runTrial(trial, params, clock, nullptr, currentTrial);
  emitTrialFooter(clock, !advanced); // an abort repeats the same slot
  if (advanced)
  {
    currentTrial++;                   // Advance only on a completed trial
    applyStage(params, currentTrial); // Ramp holds/windows for the new count
    if (currentTrial >= params.numTrials)
      endCurrentSession();
  }
#else
  /* Re-select only after a trial that advanced: an abort or a correction repeats the same row. */
  if (currentTrialPtr == nullptr)
    currentTrialPtr = selector.selectNext();

  emitTrialHeader(clock, *currentTrialPtr);
  bool advanced = runTrial(*currentTrialPtr, params, clock, &policy, currentTrial);
  emitTrialFooter(clock, !advanced); // an abort or a correction repeats the same side
  if (advanced)
  {
    currentTrial++;                   // Advance only on a completed/advancing trial
    applyStage(params, currentTrial); // ramp holds/windows for the new count
    // A repeat never reaches here, so it consumes no budget; a no-go row has none.
    if (currentTrialPtr->isGo)
      correction.onAdvance(currentTrialPtr->correctWell == rightWell);
    currentTrialPtr = nullptr; // force a fresh selection next loop
    if (currentTrial >= params.numTrials)
      endCurrentSession();
  }
#endif
}
