/*  GRGL_Sim.ino -- GRGL with a simulated animal, over the real serial protocol, on the real
    parameters and in real time.
    Author: Chase Johnston

    CAUTION: IT DRIVES THE REAL HARDWARE, FLUID LINES INCLUDED. A default session is 200 trials
    and every correct one pulses a reward line. Run it with the lines dry or a catch vessel under
    the wells.

    The animal modelled warms up, learns both sides alike, then sates over the last ~15%
    (FATIGUE_FRAC).

    SIM_SPEEDUP above 1 shortens every gap, so the printed timestamps are no longer a real
    session's.

    Outcomes, all between the header and END_TRIAL:
    - reward: LIGHTS_ON, ODOR_POKE, ODOR_x_ON, ODOR_OFF, ODOR_UNPOKE, LIGHTS_OFF, WATER_POKE,
      CORRECT, FLUID, STOP_FLUID, WATER_UNPOKE
    - hold failure (a consummatory failure, NOT a wrong choice): ... WATER_POKE,
      WATER_UNPOKE_EARLY
    - wrong well: ... WATER_POKE(other), WATER_POKE_ERROR(other)
    - aborted, with INVALID_TRIAL: LAZY_RAT, ODOR_UNPOKE_EARLY (no odor-on code) or
      ODOR_UNPOKE_EARLY_SAMPLING */

#include "TaskPins.h"    // GENERATED: this rig's pins. Must precede BehaviorBox.h.
#include <BehaviorBox.h> // strobe vocabulary, TaskParams, the shared anti-bias selector

/* 1 runs in real time. More divides every gap, for a smoke test only: the printed times are then wrong. */
const int SIM_SPEEDUP = 1;

/* Every phase duration comes from here, filled by the START line. */
TaskParams params;

/* The gaps the animal drives, which no parameter supplies (ms). */
const int APPROACH_TIME = 300; // lights on -> odor poke (an engaged rat)
const int WITHDRAW_TIME = 150; // odor off -> odor unpoke; fluid well unpoke

/* Session shape (the rat model, not the task -- the task is params). */
const float SIM_START_ACC = 0.10; // POLICY_ODOR accuracy at trial 0
const float SIM_END_ACC = 0.80;   // POLICY_ODOR accuracy by the last trial

/* Engagement over the session, a U: warm-up, steady, satiation. */
const float WARMUP_FRAC = 0.15;   // engagement warms up over the first ~15%
const float FATIGUE_FRAC = 0.85;  // satiation: aborts rise over the last ~15%
const float ABORT_WARMUP = 0.35;  // abstain prob at trial 0
const float ABORT_STEADY = 0.07;  // steady mid-session abstain prob
const float ABORT_FATIGUE = 0.22; // late satiation abstain prob (< 1)

/* Releasing the correct well early. Right leaks more than left on purpose, so that lateralized views
   have something to show. */
const float HOLD_FAIL_PROB_R = 0.18;
const float HOLD_FAIL_PROB_L = 0.06;

/* Simulated-rat policy -- how the rat picks a well given the correct side. */
#define POLICY_ALWAYS_RIGHT 0 // ignores odor, always goes right (shows anti-bias at work)
#define POLICY_RANDOM 1       // ignores odor, 50/50
#define POLICY_ODOR 2         // uses odor: picks correct side with ramping accuracy
const int SIM_POLICY = POLICY_ODOR;

/* The firmware's own trial table, selector and penalty, not a mirror of them. */
static TrialType simTrials[] = { // not const: START overwrites each row's rewardTime
    TrialType(true, Odors[0], rightWell, RIGHT_WELL_FL_1, BF_ODOR_1_ON, BF_FLUID_R, BF_STOP_FLUID_G_R, 100, BF_TRIAL_TYPE_1),
    TrialType(true, Odors[2], leftWell, LEFT_WELL_FL_1, BF_ODOR_3_ON, BF_FLUID_L, BF_STOP_FLUID_G_L, 100, BF_TRIAL_TYPE_2),
};
const int simTrialCount = (int)(sizeof(simTrials) / sizeof(simTrials[0]));
const TrialType *const simGoRight = &simTrials[0];
AntiBiasSelector selector(simTrials, simTrialCount);

AbstentionPenalty abstention;

unsigned long sessionStart = 0;

/* The trial whose odor and fluid lines actuate() drives. */
const TrialType *activeTrial = NULL;

/*  Drive the hardware this strobe reports, as runTrial() does. If the two disagree the strobe is
    right: the stream is what gets recorded.

    Every pin is written just before its strobe, where runTrial() writes some just after:
    microseconds. */
void actuate(int code)
{
  if (code == BF_LIGHTS_ON)
    digitalWrite(trialLight, HIGH);
  else if (code == BF_LIGHTS_OFF)
    digitalWrite(trialLight, LOW);
  else if (activeTrial == NULL)
    return;
  else if (code == activeTrial->odorOnCode)
    digitalWrite(vac, HIGH); // close the N.O.V., directing odor to the port
  else if (code == BF_ODOR_OFF || code == BF_ODOR_UNPOKE_EARLY || code == BF_ODOR_UNPOKE_EARLY_SAMPLING)
  {
    digitalWrite(activeTrial->odorPin, LOW);
    digitalWrite(vac, LOW);
  }
  else if (code == BF_LAZY_RAT)
  {
    digitalWrite(activeTrial->odorPin, LOW);
    digitalWrite(trialLight, LOW);
  }
  else if (code == activeTrial->fluidEventCode)
    digitalWrite(Fluids[activeTrial->rewardIndex], HIGH);
  else if (code == activeTrial->stopFluidCode)
    digitalWrite(Fluids[activeTrial->rewardIndex], LOW);
}

/* Print one strobe as emitStrobe() does, sync pulse included, then wait out the phase it opens. */
void emit(int code, unsigned long gap)
{
  actuate(code);
  syncGap();
  unsigned long ts = millis() - sessionStart;
  unsigned long rose = syncRise();
  char buf[16];
  sprintf(buf, "%03d\t%lu", code, ts);
  Serial.println(buf);
  syncFall(rose);
  unsigned long d = gap / SIM_SPEEDUP;
  if (d > 0)
    delay(d);
}

/* Prime the odor BEFORE the light, as runTrial() does, so it has reached the port when the animal is invited. */
void beginTrial(const TrialType *trial)
{
  activeTrial = trial;
  digitalWrite(trial->odorPin, HIGH);
  delay(params.primingDelay / SIM_SPEEDUP);
}

/* Every line low at the trial boundary, in case a path out of a trial left a valve open. */
void endTrial()
{
  if (activeTrial == NULL)
    return;
  digitalWrite(activeTrial->odorPin, LOW);
  digitalWrite(Fluids[activeTrial->rewardIndex], LOW);
  digitalWrite(trialLight, LOW);
  digitalWrite(vac, LOW);
}

/* Accuracy over the session: a smoothstep from SIM_START_ACC to SIM_END_ACC. */
float rewardProb(int i)
{
  if (params.numTrials <= 1)
    return SIM_END_ACC;
  float frac = (float)i / (params.numTrials - 1);
  if (frac < 0) frac = 0;
  if (frac > 1) frac = 1;
  float s = frac * frac * (3.0 - 2.0 * frac); // smoothstep (slow-fast-slow S)
  return SIM_START_ACC + (SIM_END_ACC - SIM_START_ACC) * s;
}

float abortProbAt(int i)
{
  int warmEnd = (int)(WARMUP_FRAC * params.numTrials);
  int fatigueStart = (int)(FATIGUE_FRAC * params.numTrials);
  if (warmEnd > 0 && i < warmEnd)
  {
    float w = (float)i / warmEnd;
    return ABORT_WARMUP + (ABORT_STEADY - ABORT_WARMUP) * w;
  }
  if (i >= fatigueStart)
    return ABORT_FATIGUE;
  return ABORT_STEADY;
}

bool ratGoesRight(bool correctIsRight, int i)
{
  switch (SIM_POLICY)
  {
  case POLICY_ALWAYS_RIGHT:
    return true;
  case POLICY_ODOR:
  {
    bool correctPick = grglFrand() < rewardProb(i); // accuracy ramps with learning
    return correctPick ? correctIsRight : !correctIsRight;
  }
  case POLICY_RANDOM:
  default:
    return grglFrand() < 0.5;
  }
}

/* Correct choices are faster and tighter, and the left a touch slower. Kept inside the response window. */
int movementTime(bool goRight, bool correct)
{
  int base = correct ? 400 : 850;
  int jitter = correct ? 150 : 300;
  if (!goRight)
    base += 100;
  int m = base + (int)random(-jitter, jitter + 1);
  // Unsigned: a window under 50 ms must not wrap to a cap of four billion.
  unsigned long cap = params.fluidWellPoll > 150 ? params.fluidWellPoll - 50 : 100;
  if (m < 80) m = 80;
  if ((unsigned long)m > cap) m = (int)cap;
  return m;
}

/* How long the well was held before an early release: mostly near misses, always under fluidWellHold. */
long holdFailDuration()
{
  long hold = (long)params.fluidWellHold;
  if (hold < 10)
    return hold > 1 ? random(1, hold) : 0;
  if (grglFrand() < 0.6)
    return random(hold * 4 / 5, hold - 1); // near-miss cluster
  return random(hold / 5, hold * 4 / 5);   // earlier releases
}

/* An odor-port hold that fails, always under odorPokeHold. */
long partialOdorHold()
{
  long hold = (long)params.odorPokeHold;
  if (hold < 10)
    return hold > 1 ? random(1, hold) : 0;
  return random(hold / 4, hold - 5);
}

/* Well outcomes for an administered Go trial. */
#define OUT_REWARD 0     // correct well, held to fluid        -> reward
#define OUT_WRONG_WELL 1 // wrong well                         -> error
#define OUT_HOLD_FAIL 2  // correct well, released before hold -> hold-fail

/* A trial sampled to completion, then a well outcome. goRight: odor 1, right well; else odor 3, left. */
void goTrial(bool goRight, int outcome)
{
  emit(BF_LIGHTS_ON, APPROACH_TIME);          // lights on -> rat pokes odor port
  emit(BF_ODOR_POKE, params.odorPokeHold);    // pre-odor hold before odor delivery
  emit(goRight ? BF_ODOR_1_ON : BF_ODOR_3_ON,
       params.odorPokeHold);                  // vac closed, odor sample hold
  emit(BF_ODOR_OFF, WITHDRAW_TIME);           // odor off -> rat withdraws
  bool correct = (outcome != OUT_WRONG_WELL); // reward & hold-fail are both correct-well
  emit(BF_ODOR_UNPOKE, 0);   // withdrew from the port; the light drops next
  emit(BF_LIGHTS_OFF, movementTime(goRight, correct)); // then movement to the well
  switch (outcome)
  {
  case OUT_REWARD: // correct well, held to fluid
    emit(goRight ? BF_WATER_POKE_R : BF_WATER_POKE_L,
         params.fluidWellHold); // hold cleared -> the outcome, then fluid
    emit(BF_CORRECT, 0);
    emit(goRight ? BF_FLUID_R : BF_FLUID_L, activeTrial->rewardTime); // this type's volume
    emit(goRight ? BF_STOP_FLUID_G_R : BF_STOP_FLUID_G_L,
         WITHDRAW_TIME); // drinking, then the animal withdraws
    emit(goRight ? BF_WATER_UNPOKE_R : BF_WATER_UNPOKE_L,
         params.standardITI); // left the well; the ITI runs from here
    // Only a completed correct trial defuses the escalator, as in runTrial().
    abstention.reset();
    break;
  case OUT_HOLD_FAIL: // correct well, released early
    emit(goRight ? BF_WATER_POKE_R : BF_WATER_POKE_L,
         holdFailDuration()); // released before fluidWellHold
    emit(goRight ? BF_WATER_UNPOKE_EARLY_R : BF_WATER_UNPOKE_EARLY_L,
         params.noPokeHoldTimeout); // failure-to-hold timeout
    break;
  case OUT_WRONG_WELL: // poke the OTHER well, then its error
    emit(goRight ? BF_WATER_POKE_L : BF_WATER_POKE_R, 0); // classified immediately
    emit(goRight ? BF_WATER_POKE_ERROR_L : BF_WATER_POKE_ERROR_R,
         params.errorDelay); // wrong-well timeout
    break;
  }
}

/* The light comes on and the animal never pokes. */
void lazyTrial(int completedTrials)
{
  emit(BF_LIGHTS_ON, params.odorPortTimeout); // whole poke window elapses, no poke
  emit(BF_LAZY_RAT, 0);
  emit(BF_LIGHTS_OFF,
       abstention.nextDelay(escalationArmed(params, completedTrials)));
}

/* The animal leaves before the odor is delivered, so there is no odor-on strobe. */
void earlyOdorPreVac()
{
  emit(BF_LIGHTS_ON, APPROACH_TIME);
  emit(BF_ODOR_POKE, partialOdorHold()); // bails before the pre-odor hold completes
  emit(BF_ODOR_UNPOKE_EARLY, 0);
  emit(BF_LIGHTS_OFF, params.noPokeHoldTimeout);
}

/* The animal leaves while sampling: odor-on is sent, ODOR_OFF and ODOR_UNPOKE are not. */
void earlyOdorSampling(bool goRight)
{
  emit(BF_LIGHTS_ON, APPROACH_TIME);
  emit(BF_ODOR_POKE, params.odorPokeHold); // cleared pre-odor hold -> odor on
  emit(goRight ? BF_ODOR_1_ON : BF_ODOR_3_ON,
       partialOdorHold()); // bails during the sample hold
  emit(BF_ODOR_UNPOKE_EARLY_SAMPLING, 0);
  emit(BF_LIGHTS_OFF, params.noPokeHoldTimeout);
}

void waitForStart(TaskParams &p)
{
  announceReady();
  awaitStart(p);
}

void setup()
{
  initBoxHardware(); // configure every box pin + land all outputs LOW
  Serial.begin(BOX_BAUD_RATE);
  delay(50); // let the post-reset serial settle

  /* For a bare START only; the app always sends NT. 200 trials is about 40 minutes. */
  params.numTrials = 200;

  waitForStart(params);
  applyRewardTimes(params, simTrials, simTrialCount); // RW1/RW2 onto the rows

  beginSessionRng(params);
  selector.configure(params);
  abstention.configure(params); // base, step, ceiling and the GUI on/off toggle

  sessionStart = millis();
  emit(BF_START_SESSION, 0); // the priming window now opens inside the loop

  int completed = 0; // advancing trials, which is what the stage ramp counts
  for (int i = 0; i < params.numTrials; i++)
  {
    // A STOP that arrived during the last trial.
    if (checkForStop())
      break;

    // The row is chosen, and named by the header, before anything is primed.
    const TrialType *trial = selector.selectNext();
    bool goRight = (trial == simGoRight);
    emit(BF_TRIAL_START, 0);
    emit(goRight ? BF_TRIAL_GO_RIGHT : BF_TRIAL_GO_LEFT, 0);
    emit(trial->typeCode, 0);

    beginTrial(trial);

    if (grglFrand() < abortProbAt(i))
    {
      float a = grglFrand();
      if (a < 0.70)
        lazyTrial(completed); // no expressed choice -> bias unchanged
      else if (a < 0.85)
        earlyOdorPreVac();
      else
        earlyOdorSampling(goRight);
      endTrial();
      emit(BF_INVALID_TRIAL, 0); // the same trial comes back: the loop re-selects,
      emit(BF_END_TRIAL, 0);     // but the animal model draws afresh either way
      continue; // an abort does not advance, so the ramp does not move
    }

    // 4. Administered trial: the simulated rat picks a well per its policy.
    bool ratRight = ratGoesRight(goRight, i);
    bool correct = (ratRight == goRight);
    int outcome;
    if (!correct)
    {
      outcome = OUT_WRONG_WELL; // wrong well -> discrimination error
    }
    else
    {
      float pHoldFail = goRight ? HOLD_FAIL_PROB_R : HOLD_FAIL_PROB_L;
      outcome = (grglFrand() < pHoldFail) ? OUT_HOLD_FAIL : OUT_REWARD;
    }
    goTrial(goRight, outcome);
    selector.recordChoice(ratRight); // expressed side feeds the anti-bias estimate
    endTrial();
    emit(BF_END_TRIAL, 0); // the outcome's delay has run: the trial closes

    completed++;
    applyStage(params, completed); // walk the ramp, so a staged profile is visible
  }

  emit(BF_END_SESSION, 0);
  shutdownHardware();
}

void loop()
{
  // One-shot script runs in setup(); nothing to do once the session ends.
}
