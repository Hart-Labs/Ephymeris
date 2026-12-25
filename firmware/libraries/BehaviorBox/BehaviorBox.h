/*  The library every sketch includes: the serial protocol, TaskParams, the trial runner and the
    selection policies.
    Author: Chase Johnston (2026)

    No dynamic allocation, and no virtual dispatch in a trial loop. */

#ifndef BEHAVIOR_BOX_H
#define BEHAVIOR_BOX_H

#include <Arduino.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ==== 1. Pins and strobe codes ==== */
#include "BoxPins.h"
#include "BoxStrobes.h"

/* ==== 2. Trial primitives ==== */
/* Encapsulates trial timestamps relative to recording start (millis-based). */
struct TrialClock
{
  unsigned long recStart  = 0;
  unsigned long currentTS = 0;

  void beginSession()
  {
    currentTS = millis();
    recStart  = currentTS;
  }

  unsigned long elapsed()
  {
    currentTS = millis();
    return currentTS - recStart;
  }
};

/* Uniform random float in [0, 1), built on Arduino's random(). */
inline float grglFrand()
{
  return random(0, 10000) / 10000.0;
}

/* One row of the trial table. The rows themselves are in the sketch's TaskTrials.h. */
struct TrialType
{
  const bool isGo;
  const int odorPin;        // Odor solenoid pin
  const int correctWell;    // pin of correct well, or -1 for no-go
  const int rewardIndex;    // Index into Fluids[], or -1 for no-go
  const int odorOnCode;     // host code for Odor on (distinct between odors)
  const int fluidEventCode; // host code for fluid delivery
  const int stopFluidCode;  // host code for fluid stop
  /* Solenoid open time (ms), which IS the delivered volume. The profile's default is compiled in;
     RW<slot+1> on a SET line overwrites it (applyRewardTimes). */
  int rewardTime;
  /* BF_TRIAL_TYPE_<slot+1>, sent in every trial's header. Looked up by name, never computed. */
  const int typeCode;

  TrialType(bool isGo, int odorPin, int correctWell, int rewardIndex,
            int odorOnCode, int fluidEventCode, int stopFluidCode, int rewardTime,
            int typeCode = 0)
      : isGo(isGo), odorPin(odorPin), correctWell(correctWell),
        rewardIndex(rewardIndex), odorOnCode(odorOnCode),
        fluidEventCode(fluidEventCode), stopFluidCode(stopFluidCode),
        rewardTime(rewardTime), typeCode(typeCode) {}
};

/* TRIAL_TYPE_1..99 are the header codes the vocabulary reserves for table rows. */
#define BOX_TRIAL_TYPE_LIMIT 99

/* A trial type and its share of a pool. An unfilled slot has weight 0 and is never drawn. */
struct TrialWeight
{
  const TrialType *type;
  int weight;

  TrialWeight() : type(NULL), weight(0) {}
  TrialWeight(const TrialType &type, int weight) : type(&type), weight(weight) {}
};

/*  Fill `trials` from `pool` in blocks of `blockSize`: exact proportional counts, any remainder by
    weighted draw, then a Fisher-Yates shuffle.

    Draws from the stream beginSessionRng() seeded, and must never seed it: a second seeding site
    is how every session came to run one identical order. */
inline void generateTrials(const TrialType *trials[], int numTrials, int blockSize,
                           TrialWeight pool[], int poolSize)
{
  int totalWeight = 0;
  for (int i = 0; i < poolSize; i++)
    totalWeight += pool[i].weight;

  /* All-zero weights would divide by zero, which on AVR is a silent wrong answer. */
  if (totalWeight <= 0)
  {
    for (int i = 0; i < poolSize; i++)
      pool[i].weight = 1;
    totalWeight = poolSize;
  }

  for (int blockStart = 0; blockStart < numTrials; blockStart += blockSize)
  {
    int curBlockSize = min(blockSize, numTrials - blockStart);
    int filled = 0;

    // 1. Fill block with exact proportional counts
    for (int i = 0; i < poolSize; i++)
    {
      int count = (long)curBlockSize * pool[i].weight / totalWeight;
      for (int j = 0; j < count; j++)
        trials[blockStart + filled++] = pool[i].type;
    }

    // 2. Distribute any remainder slots via weighted random
    while (filled < curBlockSize)
    {
      int roll = random(0, totalWeight);
      int cumulative = 0;
      for (int j = 0; j < poolSize; j++)
      {
        cumulative += pool[j].weight;
        if (roll < cumulative)
        {
          trials[blockStart + filled++] = pool[j].type;
          break;
        }
      }
    }

    // 3. Fisher-Yates shuffle the block
    for (int i = curBlockSize - 1; i > 0; i--)
    {
      int j = random(0, i + 1);
      const TrialType *temp = trials[blockStart + i];
      trials[blockStart + i] = trials[blockStart + j];
      trials[blockStart + j] = temp;
    }
  }
}

/* ==== 3. Serial protocol ==== */
/*  A strobe is "%03d\t<ms>" with a sync pulse around the print: wait out the LOW gap, stamp, rise,
    print while HIGH, hold out the width, fall. The rising edge is the event's time on the
    recording clock, so nothing may sit between the stamp and the rise.

    delayMicroseconds(), not a micros() spin: the host shim's clock moves only when told to. */
inline unsigned long &syncLastFallMicros()
{
  static unsigned long lastFall = 0;
  return lastFall;
}

inline void syncGap()
{
#if BOX_PIN_SYNC_OUT >= 0
  unsigned long sinceFall = micros() - syncLastFallMicros();
  if (sinceFall < (unsigned long)BOX_SYNC_GAP_US)
    delayMicroseconds((unsigned int)(BOX_SYNC_GAP_US - sinceFall));
#endif
}

/* Returns micros() at the rising edge, for syncFall() to measure against. */
inline unsigned long syncRise()
{
#if BOX_PIN_SYNC_OUT >= 0
  digitalWrite(syncOut, HIGH);
#endif
  return micros();
}

inline void syncFall(unsigned long rose)
{
#if BOX_PIN_SYNC_OUT >= 0
  unsigned long high = micros() - rose;
  if (high < (unsigned long)BOX_SYNC_PULSE_US)
    delayMicroseconds((unsigned int)(BOX_SYNC_PULSE_US - high));
  digitalWrite(syncOut, LOW);
  syncLastFallMicros() = micros();
#else
  (void)rose;
#endif
}

/*  The strobe line alone, with no pulse: what emitStrobe prints. */
inline void printStrobe(int eventCode, unsigned long timestamp)
{
  char buf[16];
  snprintf(buf, sizeof(buf), "%03d	%lu", eventCode, timestamp);
  Serial.println(buf);
}

inline void emitStrobe(TrialClock &clock, int eventCode)
{
  syncGap();
  unsigned long timestamp = clock.elapsed();
  unsigned long rose = syncRise();
  printStrobe(eventCode, timestamp);
  syncFall(rose);
}

/*  Blocking read of one line; for setup() only. True on a non-empty line, whose ending is stripped.
    An overlong line is truncated and its tail drained. */
inline bool readLineInto(char *dst, size_t cap)
{
  size_t len = 0;
  while (true)
  {
    while (Serial.available() == 0)
      delay(2); // idle politely until a byte arrives
    char c = (char)Serial.read();
    if (c == '\r' || c == '\n')
    {
      if (len == 0)
        return false;
      dst[len] = '\0';
      return true;
    }
    if (len < cap - 1)
      dst[len++] = c;
    // else: overflow byte -- drop it
  }
}

/*  Non-blocking poll for a "STOP" line, called at each trial boundary. A partial line is kept
    across calls; any other line is discarded. */
inline bool checkForStop()
{
  static char buf[8];
  static size_t len = 0;

  while (Serial.available() > 0)
  {
    char c = (char)Serial.read();
    if (c == '\r' || c == '\n')
    {
      bool isStop = (len > 0 && strcmp(buf, "STOP") == 0);
      len = 0;
      if (isStop)
        return true;
    }
    else if (len < sizeof(buf) - 1)
    {
      buf[len++] = c;
      buf[len] = '\0';
    }
    // else: overflow byte -- drop it, line can't be "STOP" anyway
  }
  return false;
}

/* Non-blocking line reader for the utility sketches: poll() is true once per completed line. */
class CommandReader
{
public:
  bool poll()
  {
    while (Serial.available() > 0)
    {
      char c = (char)Serial.read();
      if (c == '\r' || c == '\n')
      {
        if (_len > 0)
        {
          _buf[_len] = '\0';
          _len = 0;
          return true;
        }
      }
      else if (_len < CAP - 1)
      {
        _buf[_len++] = c;
      }
      // else: overflow byte -- drop it
    }
    return false;
  }

  const char *line() const { return _buf; }

private:
  static const size_t CAP = 48;
  char _buf[CAP] = {0};
  size_t _len = 0;
};

/* ==== 4. Hardware ==== */
/* Every output off. Emits no strobe: it also runs before the clock is stamped. */
inline void shutdownHardware()
{
  for (int i = 0; i < NUM_ODORS; i++)
    digitalWrite(Odors[i], LOW);
  for (int i = 0; i < NUM_FLUIDS; i++)
    digitalWrite(Fluids[i], LOW);
  digitalWrite(trialLight, LOW);
  digitalWrite(vac, LOW);
#if BOX_PIN_SYNC_OUT >= 0
  // Driven LOW, not left floating: a recording controller reads noise as events.
  digitalWrite(syncOut, LOW);
#endif
}

inline void initBoxHardware()
{
  for (int i = 0; i < NUM_ODORS; i++)
    pinMode(Odors[i], OUTPUT);
  for (int i = 0; i < NUM_FLUIDS; i++)
    pinMode(Fluids[i], OUTPUT);
  pinMode(odorPort, INPUT_PULLUP);
  pinMode(leftWell, INPUT_PULLUP);
  pinMode(rightWell, INPUT_PULLUP);
  pinMode(trialLight, OUTPUT);
  pinMode(vac, OUTPUT);
#if BOX_PIN_SYNC_OUT >= 0
  pinMode(syncOut, OUTPUT);
#endif
  shutdownHardware();
}

/* False the moment the beam at `pin` breaks HIGH (unpoked) within `duration` ms. */
inline bool verifySensor(int pin, unsigned long duration, unsigned long pollMs)
{
  unsigned long start = millis();
  while (millis() - start < duration)
  {
    if (digitalRead(pin) == HIGH)
      return false; // INPUT_PULLUP: HIGH = beam intact = unpoked
    delay(pollMs);
  }
  return true;
}

/* ==== 5. Task parameters ==== */
/* Largest sliding bias window the anti-bias selector's ring buffer can hold. */
#define BEHAVIOR_MAX_BIAS_WINDOW 32

/*  Rows in the ramp table. A generated TaskPins.h sets it together with BOX_STAGE_KEY_LIST. */
#ifndef NUM_STAGES
#define NUM_STAGES 5
#endif

/*  Trial types a profile may declare: sizes poolWeights[], rewardTimes[] and the selectors' side
    lists. A generated TaskPins.h sets it together with the two key lists below. */
#ifndef BOX_MAX_TRIAL_TYPES
#define BOX_MAX_TRIAL_TYPES 4
#endif

/*  Which selector the sketch runs, set by BOX_SELECTION_MODE in TaskPins.h.
    ANTIBIAS: a side drawn against recent bias, then a type from it uniformly.
    POOL: a block-shuffled sequence from poolWeights.
    WEIGHTED: the anti-bias side draw, then a type from it by poolWeights.

    All must be defined: `#if` reads an undefined name as 0, which would compile the wrong mode. */
#ifndef BOX_SELECT_ANTIBIAS
#define BOX_SELECT_ANTIBIAS 0
#endif
#ifndef BOX_SELECT_POOL
#define BOX_SELECT_POOL 1
#endif
#ifndef BOX_SELECT_WEIGHTED
#define BOX_SELECT_WEIGHTED 2
#endif
#ifndef BOX_SELECTION_MODE
#define BOX_SELECTION_MODE BOX_SELECT_ANTIBIAS
#endif

/* A trial count no session reaches: the largest 16-bit int. 100000 would wrap negative. */
#define STAGE_UNREACHABLE 32767

/*  One ramp row, in force from `trials` completed trials. A plain aggregate, so that brace
    initialisation stays legal in the core's C++11. */
struct StageStep
{
  int trials;                    // completed trials at which this row engages
  unsigned long odorPokeHold;    // hold before odor delivery AND during sampling (ms)
  unsigned long fluidWellHold;   // hold at the fluid well before reward (ms)
  unsigned long fluidWellPoll;   // window to respond after successful sampling (ms)
  unsigned long odorPortTimeout; // window to poke following trial light on (ms)
};

/*  Every operator-tunable parameter. To add one: a field here and a row in TASK_PARAM_LIST.

    Durations are unsigned long: an int is 16 bits on AVR, so 45 s would wrap negative and delay()
    would wait 49.7 days. */
struct TaskParams
{
  /* --- timings the ramp never touches --- */
  unsigned long errorDelay = 20000;        // timeout after an incorrect response
  unsigned long nogoWellPoll = 2000;       // withhold window on no-go trials
  unsigned long lazyRatDelay = 6000;       // base penalty for failing to initiate
  unsigned long lazyEscalateStep = 6000;   // added per CONSECUTIVE lazy trial
  unsigned long lazyDelayMax = 30000;      // ceiling on the escalated lazy penalty
  unsigned long noPokeHoldTimeout = 10000; // penalty for failing to hold a poke
  unsigned long standardITI = 4000;        // intertrial interval on correct trials
  unsigned long primingDelay = 1000;       // odor primed before the trial light
  unsigned long pollingRate = 5;           // IR sensor polling interval (ms)

  /* --- session policy --- */
  int correctionLeft = 0;            // CL: leading correction budget, LEFT-correct trials
  int correctionRight = 0;           // CR: leading correction budget, RIGHT-correct trials
  bool lazyEscalationEnabled = true; // LAZY: escalating lazy-rat penalty on/off
  int lazyEscalationStage = 0;       // the ramp row from which the penalty may escalate; 0 is from trial 0

  /* --- trial generation --- */
  int numTrials = 1000;              // session cap
  int blockSize = 30;                // pool proportions enforced within each block
  int poolWeights[BOX_MAX_TRIAL_TYPES] = {1}; // pool and weighted modes; the rest zero-fill

  /*  Slot i is kTrials[i]. -1 means "not sent" and keeps the compiled value; a sent 0 is a real,
      dry reward. */
  int rewardTimes[BOX_MAX_TRIAL_TYPES];

  /* --- adaptive anti-bias selection (ignored by shaping) --- */
  int biasWindow = 20;         // sliding window of recent expressed choices
  int maxConsecutiveSide = 10; // hard cap on consecutive identical correct sides
  float debiasStrength = 0.5f; // how hard to push against the rat's bias
  float pSideMin = 0.02f;      // clamp on P(correct side) -- never fully
  float pSideMax = 0.98f;      // deterministic, which would itself be a cue

  /* --- the ramp --- */
  StageStep stage[NUM_STAGES];

  /*  A brace initialiser cannot follow NUM_STAGES: a short one zero-fills the last rows, which
      would then engage from trial 0. */
  TaskParams()
  {
    for (int i = 0; i < BOX_MAX_TRIAL_TYPES; i++)
      rewardTimes[i] = -1; // "not sent" -- see the field
    for (int i = 0; i < NUM_STAGES; i++)
      stage[i] = StageStep{STAGE_UNREACHABLE, 500, 200, 2000, 4000};
    stage[0].trials = 0;
  }

  /* --- the ramp row in force, copied here by applyStage(); the trial runner reads only these --- */
  unsigned long odorPokeHold = 500;
  unsigned long fluidWellHold = 200;
  unsigned long fluidWellPoll = 2000;
  unsigned long odorPortTimeout = 4000;

  /* 0: the host sent none, and beginSessionRng() falls back to the clock. */
  unsigned long trialSeed = 0;
};

/* The ramp row in force at this trial count. */
inline int liveStage(const TaskParams &p, int completedTrials)
{
  for (int i = NUM_STAGES - 1; i > 0; --i)
    if (completedTrials >= p.stage[i].trials)
      return i;
  return 0;
}

/* Call before the first trial and after each completed one. */
inline void applyStage(TaskParams &p, int completedTrials)
{
  const StageStep &s = p.stage[liveStage(p, completedTrials)];
  p.odorPokeHold = s.odorPokeHold;
  p.fluidWellHold = s.fluidWellHold;
  p.fluidWellPoll = s.fluidWellPoll;
  p.odorPortTimeout = s.odorPortTimeout;
}

inline bool escalationArmed(const TaskParams &p, int completedTrials)
{
  return liveStage(p, completedTrials) >= p.lazyEscalationStage;
}

/*  The per-slot keys the SET grammar can reach. A list longer than its count would write past the
    array, so each is generated together with its count and asserted below. */
#ifndef BOX_POOL_KEY_LIST
#define BOX_POOL_KEY_LIST                   \
  P_INT("PW1", poolWeights[0])              \
  P_INT("PW2", poolWeights[1])              \
  P_INT("PW3", poolWeights[2])              \
  P_INT("PW4", poolWeights[3])
#endif

#ifndef BOX_REWARD_KEY_LIST
#define BOX_REWARD_KEY_LIST                 \
  P_INT("RW1", rewardTimes[0])              \
  P_INT("RW2", rewardTimes[1])              \
  P_INT("RW3", rewardTimes[2])              \
  P_INT("RW4", rewardTimes[3])
#endif

#ifndef BOX_STAGE_KEY_LIST
#define BOX_STAGE_KEY_LIST                  \
  P_STAGE(0) P_STAGE(1) P_STAGE(2) P_STAGE(3) P_STAGE(4)
#endif

/*  A key list longer than its count is a SET token that writes past an array. */
#define P_INT(key, field) + 1
#define P_STAGE(n)        + 1
static_assert((0 BOX_POOL_KEY_LIST) <= BOX_MAX_TRIAL_TYPES, "BOX_POOL_KEY_LIST has more keys than BOX_MAX_TRIAL_TYPES");
static_assert((0 BOX_REWARD_KEY_LIST) <= BOX_MAX_TRIAL_TYPES, "BOX_REWARD_KEY_LIST has more keys than BOX_MAX_TRIAL_TYPES");
static_assert((0 BOX_STAGE_KEY_LIST) <= NUM_STAGES, "BOX_STAGE_KEY_LIST has more rows than NUM_STAGES");
#undef P_INT
#undef P_STAGE

/*  Every key the SET grammar accepts, once; the parser and the clamp report expand it. A row's macro
    must match its field's type. */
#define TASK_PARAM_LIST                     \
  P_ULONG("ERR", errorDelay)                \
  P_ULONG("NWP", nogoWellPoll)              \
  P_ULONG("LZD", lazyRatDelay)              \
  P_ULONG("LZS", lazyEscalateStep)          \
  P_ULONG("LZM", lazyDelayMax)              \
  P_ULONG("NPH", noPokeHoldTimeout)         \
  P_ULONG("ITI", standardITI)               \
  P_ULONG("PRM", primingDelay)              \
  P_ULONG("POL", pollingRate)               \
  P_INT("CL", correctionLeft)               \
  P_INT("CR", correctionRight)              \
  P_INT("LZG", lazyEscalationStage)         \
  P_INT("NT", numTrials)                    \
  P_INT("BS", blockSize)                    \
  P_INT("BW", biasWindow)                   \
  P_INT("MCS", maxConsecutiveSide)          \
  P_FLOAT("DBS", debiasStrength)            \
  P_FLOAT("PMN", pSideMin)                  \
  P_FLOAT("PMX", pSideMax)                  \
  P_BOOL("LAZY", lazyEscalationEnabled)     \
  P_ULONG("SEED", trialSeed)                \
  BOX_POOL_KEY_LIST                         \
  BOX_REWARD_KEY_LIST                       \
  BOX_STAGE_KEY_LIST

/*  One ramp row's five keys: S<n>T trials, S<n>P poke hold, S<n>H well hold,
    S<n>W well poll, S<n>O odor-port timeout. */
#define TASK_STAGE_KEYS(n)                    \
  P_INT("S" #n "T", stage[n].trials)          \
  P_ULONG("S" #n "P", stage[n].odorPokeHold)  \
  P_ULONG("S" #n "H", stage[n].fluidWellHold) \
  P_ULONG("S" #n "W", stage[n].fluidWellPoll) \
  P_ULONG("S" #n "O", stage[n].odorPortTimeout)

/*  The SET line buffer, terminator included. The host never builds a longer line; it holds the same
    number in tasks/start_command.py, and a sidecar test compares the two. */
#define SET_LINE_MAX 128

/* The trial runner in this file, announced as INTERP=<n>. Any other runner takes another number. */
#define BOX_INTERP 1

/*  The strobe-stream grammar, announced as STREAM=<n>. In grammar 2 every trial is a header, a
    timeline, exactly one outcome code and a footer (BoxStrobes.h). */
#define BOX_STREAM 2

/*  How many keys the SET lines delivered, and the CRC-32 of their tokens as received, joined by
    spaces. The host computes both over what it sent and refuses the start if they differ. */
struct ParamAudit
{
  uint32_t crc = 0xFFFFFFFFUL; // the running CRC-32, before the final inversion
  int accepted = 0;            // keys parsed; an unknown key is neither counted nor hashed

  /*  Keys whose value the board does not hold as written (ITI=40000 in an int, ITI=abc). The CRC
      is over the text and cannot see them, so the reply names each as CLAMPED. */
  static const int INEXACT_MAX = 16;
  const char *inexact[INEXACT_MAX];
  int inexactCount = 0;
  bool inexactLost = false;

  void noteInexact(const char *key)
  {
    if (isInexact(key)) return;
    if (inexactCount < INEXACT_MAX) inexact[inexactCount++] = key;
    else inexactLost = true;
  }
  void noteExact(const char *key)
  {
    for (int i = 0; i < inexactCount; i++)
      if (strcmp(inexact[i], key) == 0)
      {
        inexact[i] = inexact[--inexactCount];
        return;
      }
  }
  bool isInexact(const char *key) const
  {
    for (int i = 0; i < inexactCount; i++)
      if (strcmp(inexact[i], key) == 0) return true;
    return false;
  }

  uint32_t finalCrc() const { return ~crc; } // of nothing: 0, as zlib.crc32(b"")
};

/* An AVR int's range, written down so the host tests see the board's limits. */
#define BOX_INT_MIN (-32768L)
#define BOX_INT_MAX 32767L

/* An AVR unsigned long's, likewise. */
#define BOX_ULONG_MAX 4294967295UL

/*  Each returns what the board will hold, and sets `exact` when that is exactly what was written:
    all of the text is a number, in range and finite. */
inline int parseIntField(const char *v, bool &exact)
{
  char *end;
  long x = strtol(v, &end, 10);
  exact = end != v && *end == '\0' && x >= BOX_INT_MIN && x <= BOX_INT_MAX;
  if (x < BOX_INT_MIN) x = BOX_INT_MIN;
  if (x > BOX_INT_MAX) x = BOX_INT_MAX;
  return (int)x;
}

inline float parseFloatField(const char *v, bool &exact)
{
  char *end;
  float f = (float)strtod(v, &end);
  exact = end != v && *end == '\0' && (f - f) == 0.0f; // finite: infinity and NaN fail this
  return f;
}

inline unsigned long parseUlongField(const char *v, bool &exact)
{
  char *end;
  errno = 0;
  unsigned long x = strtoul(v, &end, 10);
  exact = end != v && *end == '\0' && v[0] != '-' && errno != ERANGE && x <= BOX_ULONG_MAX;
  if (x > BOX_ULONG_MAX) x = BOX_ULONG_MAX;
  return x;
}

/* The reflected CRC-32 (0xEDB88320), bit by bit: a table would cost 1 KB of RAM. */
inline void crc32Feed(ParamAudit &a, const char *s, size_t n)
{
  for (size_t i = 0; i < n; i++)
  {
    a.crc ^= (uint8_t)s[i];
    for (int bit = 0; bit < 8; bit++)
      a.crc = (a.crc >> 1) ^ (0xEDB88320UL & (0UL - (a.crc & 1UL)));
  }
}

/*  Count one accepted token and hash it as the host wrote it. */
inline void auditAccept(ParamAudit &a, const char *key, const char *value)
{
  if (a.accepted > 0)
    crc32Feed(a, " ", 1);
  crc32Feed(a, key, strlen(key));
  crc32Feed(a, "=", 1);
  crc32Feed(a, value, strlen(value));
  a.accepted++;
}

/* Hold every field to a range the trial runner can survive: an operator typed these. */
inline void clampTaskParams(TaskParams &p)
{
  if (p.correctionLeft < 0) p.correctionLeft = 0;
  if (p.correctionRight < 0) p.correctionRight = 0;
  if (p.pollingRate < 1) p.pollingRate = 1;
  if (p.numTrials < 1) p.numTrials = 1;
  if (p.blockSize < 1) p.blockSize = 1;
  if (p.biasWindow < 1) p.biasWindow = 1;
  if (p.biasWindow > BEHAVIOR_MAX_BIAS_WINDOW) p.biasWindow = BEHAVIOR_MAX_BIAS_WINDOW;
  if (p.maxConsecutiveSide < 1) p.maxConsecutiveSide = 1;
  if (p.lazyEscalationStage < 0) p.lazyEscalationStage = 0;
  if (p.lazyEscalationStage >= NUM_STAGES) p.lazyEscalationStage = NUM_STAGES - 1;
  if (p.pSideMin < 0.0f) p.pSideMin = 0.0f;
  if (p.pSideMax > 1.0f) p.pSideMax = 1.0f;
  if (p.pSideMax < p.pSideMin) p.pSideMax = p.pSideMin;
  for (int i = 0; i < BOX_MAX_TRIAL_TYPES; i++)
    if (p.poolWeights[i] < 0) p.poolWeights[i] = 0;
  // Any negative reads as "not sent". A sent 0 ms is a choice, and stays.
  for (int i = 0; i < BOX_MAX_TRIAL_TYPES; i++)
    if (p.rewardTimes[i] < 0) p.rewardTimes[i] = -1;
}

/*  Parse `<VERB> <KEY>=<value> ...`, the grammar SET and START share, modifying `line`. Unknown keys
    are ignored and missing ones keep p's value. Does not clamp: a later SET line may change what
    a clamp is judged against. */
inline void parseParamTokens(char *line, TaskParams &p, ParamAudit *audit)
{
  for (char *tok = strtok(line, " "); tok != NULL; tok = strtok(NULL, " "))
  {
    char *eq = strchr(tok, '=');
    if (eq == NULL)
      continue; // the leading verb, and any bare word
    *eq = '\0';
    const char *k = tok;
    const char *v = eq + 1;

#define PARAM_NOTE(key, exact) if (audit) { if (exact) audit->noteExact(key); else audit->noteInexact(key); auditAccept(*audit, k, v); }
#define P_INT(key, field)   if (strcmp(k, key) == 0) { bool exact; p.field = parseIntField(v, exact); PARAM_NOTE(key, exact) continue; }
#define P_FLOAT(key, field) if (strcmp(k, key) == 0) { bool exact; p.field = parseFloatField(v, exact); PARAM_NOTE(key, exact) continue; }
#define P_BOOL(key, field)  if (strcmp(k, key) == 0) { bool exact; p.field = (parseIntField(v, exact) != 0); PARAM_NOTE(key, exact) continue; }
#define P_ULONG(key, field) if (strcmp(k, key) == 0) { bool exact; p.field = parseUlongField(v, exact); PARAM_NOTE(key, exact) continue; }
#define P_STAGE(n)          TASK_STAGE_KEYS(n)
    TASK_PARAM_LIST
#undef P_INT
#undef P_FLOAT
#undef P_BOOL
#undef P_ULONG
#undef P_STAGE
#undef PARAM_NOTE
  }
}

/* The verb alone or before a space: "SETUP" is not a SET. */
inline bool lineIsCommand(const char *line, const char *verb)
{
  size_t n = strlen(verb);
  return strncmp(line, verb, n) == 0 && (line[n] == '\0' || line[n] == ' ');
}

/*  Print `CLAMPED <KEY>` for every value the board would not hold as sent. Judged on a copy, so p
    keeps what the host sent until START. */
inline void reportClamped(const TaskParams &p, const ParamAudit &audit)
{
  TaskParams c = p;
  clampTaskParams(c);
  char buf[24];
#define P_INT(key, field)   if (p.field != c.field || audit.isInexact(key)) { snprintf(buf, sizeof(buf), "CLAMPED %s", key); Serial.println(buf); }
#define P_FLOAT(key, field) P_INT(key, field)
#define P_BOOL(key, field)  P_INT(key, field)
#define P_ULONG(key, field) P_INT(key, field)
#define P_STAGE(n)          TASK_STAGE_KEYS(n)
  TASK_PARAM_LIST
#undef P_INT
#undef P_FLOAT
#undef P_BOOL
#undef P_ULONG
#undef P_STAGE
  if (audit.inexactLost)
    Serial.println("CLAMPED *"); // too many to name, and still not the values sent
}

/*  Take one SET line into p and answer `PARAMS <n> <crc32>`, the running total over every SET line
    so far, after a CLAMPED line for each value that would not hold. */
inline void applySetLine(char *line, TaskParams &p, ParamAudit &audit)
{
  parseParamTokens(line, p, &audit);
  reportClamped(p, audit);
  char buf[32];
  snprintf(buf, sizeof(buf), "PARAMS %d %lu", audit.accepted, (unsigned long)audit.finalCrc());
  Serial.println(buf);
}

/* Take a START line (SEED=<n>, or a hand-typed block) into p, clamp it and apply ramp row 0. */
inline void parseStartCommand(char *line, TaskParams &p)
{
  parseParamTokens(line, p, NULL);
  clampTaskParams(p);
  applyStage(p, 0); // the live holds must reflect row 0 before trial 1 runs
}

/*  Between READY and the first trial: answer each SET line, and return once START is parsed. BEGIN
    puts p back to what it held on entry, so a refused start can be sent again. */
inline void awaitStart(TaskParams &p)
{
  const TaskParams entry = p;
  char cmd[SET_LINE_MAX];
  ParamAudit audit;
  while (true)
  {
    if (!readLineInto(cmd, sizeof(cmd)))
      continue;
    if (lineIsCommand(cmd, "BEGIN"))
    {
      p = entry;
      audit = ParamAudit();
    }
    else if (lineIsCommand(cmd, "SET"))
      applySetLine(cmd, p, audit); // fill p, then answer for what arrived
    else if (lineIsCommand(cmd, "START"))
    {
      parseStartCommand(cmd, p); // SEED, then the clamp (anything unsent keeps its default)
      return;
    }
  }
}

/* Free RAM between heap and stack, announced as FREE_RAM=<n>. A host build has no such number. */
#if defined(__AVR__)
extern char *__brkval;    // avr-libc: the heap's top once malloc has run, else 0
extern char __heap_start; // the linker's end of static data
inline int boxFreeRam()
{
  char top;
  return (int)(&top - (__brkval ? __brkval : &__heap_start));
}
#else
inline int boxFreeRam() { return 0; }
#endif

/* The host must have the other lines before READY tells it that it may send anything. */
inline void announceReady()
{
  char buf[24];
  snprintf(buf, sizeof(buf), "INTERP=%d", BOX_INTERP);
  Serial.println(buf);
  snprintf(buf, sizeof(buf), "FREE_RAM=%d", boxFreeRam());
  Serial.println(buf);
  snprintf(buf, sizeof(buf), "STREAM=%d", BOX_STREAM);
  Serial.println(buf);
  Serial.println("READY");
}

/*  Copy each reward volume the host sent onto its row of the trial table. Call once, before the first
    trial. */
inline void applyRewardTimes(const TaskParams &p, TrialType *table, int count)
{
  for (int i = 0; i < count && i < BOX_MAX_TRIAL_TYPES; i++)
    if (p.rewardTimes[i] >= 0)
      table[i].rewardTime = p.rewardTimes[i];
}

/*  Seed this run's RNG and announce the seed. Call once, before any random draw.

    The seed comes from the host: opening the port resets the board, so micros() here is nearly the
    same every run and sessions would repeat their trial orders. */
inline unsigned long beginSessionRng(const TaskParams &p)
{
  unsigned long seed = p.trialSeed;
  if (seed == 0)
    seed = micros();
  // Held to [1, 2^31-2], random()'s own state space, so the seed announced is the state in use.
  seed %= 2147483647UL;
  if (seed == 0)
    seed = 1UL;

  randomSeed(seed);
  Serial.print("SEED\t");
  Serial.println(seed);
  return seed;
}

/* ==== 6. Session policy ==== */
/*  Draws the next side against the animal's recent preference, clamped so it is never predictable
    and capped on same-side runs, then a type from that side uniformly. A no-go row has no side,
    so it is never selected. */
class AntiBiasSelector
{
public:
  /* `types` must outlive the selector. */
  AntiBiasSelector(const TrialType *types, int count,
                   int biasWindow = 20, float debiasStrength = 0.5f,
                   float pSideMin = 0.02f, float pSideMax = 0.98f,
                   int maxConsecutiveSide = 10)
      : _window(biasWindow < BEHAVIOR_MAX_BIAS_WINDOW ? biasWindow : BEHAVIOR_MAX_BIAS_WINDOW),
        _debias(debiasStrength), _pMin(pSideMin), _pMax(pSideMax),
        _maxRun(maxConsecutiveSide)
  {
    bind(types, count);
  }

  /* Split the trial table into the two side lists. */
  void bind(const TrialType *types, int count)
  {
    _types = types;
    _nRight = _nLeft = 0;
    for (int i = 0; i < count && i < BOX_MAX_TRIAL_TYPES; i++)
    {
      if (!types[i].isGo || types[i].correctWell == SENTINEL)
        continue;
      if (types[i].correctWell == rightWell)
        _right[_nRight++] = i;
      else
        _left[_nLeft++] = i;
    }
  }

  /* Adopt the run's tuning, once START is parsed. Discards history. */
  void configure(const TaskParams &p)
  {
    _window = p.biasWindow < BEHAVIOR_MAX_BIAS_WINDOW ? p.biasWindow : BEHAVIOR_MAX_BIAS_WINDOW;
    if (_window < 1)
      _window = 1;
    _debias = p.debiasStrength;
    _pMin = p.pSideMin;
    _pMax = p.pSideMax;
    _maxRun = p.maxConsecutiveSide;
    _len = _idx = _rightInWindow = 0;
  }

  /* The side the animal chose, right or wrong. */
  void recordChoice(bool wentRight)
  {
    if (_len == _window)
      _rightInWindow -= _ring[_idx];
    else
      _len++;
    _ring[_idx] = wentRight ? 1 : 0;
    _rightInWindow += _ring[_idx];
    _idx = (_idx + 1) % _window;
  }

  /* No side was chosen: a weak vote against engaging the side presented. */
  void recordAbstention(bool presentedRight) { recordChoice(presentedRight); }

  const TrialType *selectNext() { return pickFrom(drawSide()); }

  /* The side draw alone: true for right. */
  bool drawSide()
  {
    float pRight = 0.5;
    if (_len > 0)
    {
      float bias = (2.0 * _rightInWindow - _len) / (float)_len; // [-1,1]
      pRight = 0.5 - _debias * bias;
      if (pRight < _pMin)
        pRight = _pMin;
      if (pRight > _pMax)
        pRight = _pMax;
    }

    bool chooseRight = grglFrand() < pRight;

    // Hard cap: if this would extend a same-side run past the cap, flip it.
    if (_hasLast && chooseRight == _lastWasRight && _selectedRun >= _maxRun)
      chooseRight = !chooseRight;

    if (_hasLast && chooseRight == _lastWasRight)
      _selectedRun++;
    else
    {
      _lastWasRight = chooseRight;
      _hasLast = true;
      _selectedRun = 1;
    }
    return chooseRight;
  }

protected:
  /*  A type from the chosen side, uniformly. An empty side falls through to the other, and a table
      with no go rows to its first, so a one-sided task runs. */
  const TrialType *pickFrom(bool wantRight) const
  {
    const int *side = wantRight ? _right : _left;
    int n = wantRight ? _nRight : _nLeft;
    if (n == 0)
    {
      side = wantRight ? _left : _right;
      n = wantRight ? _nLeft : _nRight;
    }
    if (n == 0)
      return &_types[0];
    return &_types[side[n == 1 ? 0 : (int)random(0, n)]];
  }

  /*  The table and its two side lists (indices into it), read by the subclass. */
  const TrialType *_types = NULL;
  int _right[BOX_MAX_TRIAL_TYPES] = {0};
  int _left[BOX_MAX_TRIAL_TYPES] = {0};
  int _nRight = 0, _nLeft = 0;

private:
  int _window;
  float _debias, _pMin, _pMax;
  int _maxRun;

  int _ring[BEHAVIOR_MAX_BIAS_WINDOW] = {0};
  int _len = 0, _idx = 0, _rightInWindow = 0;
  bool _lastWasRight = false, _hasLast = false;
  int _selectedRun = 0;
};

/*  Anti-bias, with the type within a side drawn by poolWeights. The side draw does not see the
    weights, so showing a new odor more often does not move the session to one side.

    selectNext() and configure() are re-declared, not virtual: they resolve on the concrete object. */
class WeightedAntiBiasSelector : public AntiBiasSelector
{
public:
  WeightedAntiBiasSelector(const TrialType *types, int count)
      : AntiBiasSelector(types, count) {}

  void configure(const TaskParams &p)
  {
    AntiBiasSelector::configure(p);
    for (int i = 0; i < BOX_MAX_TRIAL_TYPES; i++)
      _weights[i] = p.poolWeights[i] < 0 ? 0 : p.poolWeights[i];
  }

  const TrialType *selectNext() { return pickWeighted(drawSide()); }

private:
  const TrialType *pickWeighted(bool wantRight) const
  {
    const int *side = wantRight ? _right : _left;
    int n = wantRight ? _nRight : _nLeft;
    if (n == 0)
    {
      side = wantRight ? _left : _right;
      n = wantRight ? _nLeft : _nRight;
    }
    if (n == 0)
      return &_types[0];

    long total = 0;
    for (int i = 0; i < n; i++)
      total += _weights[side[i]];
    if (total <= 0)
      return &_types[side[n == 1 ? 0 : (int)random(0, n)]]; // uniform fallback

    long roll = random(0, total);
    long cumulative = 0;
    for (int i = 0; i < n; i++)
    {
      cumulative += _weights[side[i]];
      if (roll < cumulative)
        return &_types[side[i]];
    }
    return &_types[side[n - 1]]; // unreachable: roll < total by construction
  }

  int _weights[BOX_MAX_TRIAL_TYPES] = {0};
};

/*  The lazy-rat timeout: base + consecutive * step, held at max, or the flat base while escalation is
    off. uint32_t, so the host tests do the board's arithmetic. */
class AbstentionPenalty
{
public:
  AbstentionPenalty(uint32_t baseDelay = 6000, uint32_t step = 6000, uint32_t maxDelay = 30000)
      : _base(baseDelay), _step(step), _max(maxDelay) {}

  /* Adopt the run's tuning + the GUI toggle from the parsed SET lines. */
  void configure(const TaskParams &p)
  {
    _base = (uint32_t)p.lazyRatDelay;
    _step = (uint32_t)p.lazyEscalateStep;
    _max = (uint32_t)p.lazyDelayMax;
    _enabled = p.lazyEscalationEnabled;
    _consecutive = 0;
  }

  void setEnabled(bool enabled) { _enabled = enabled; }
  void reset() { _consecutive = 0; }

  uint32_t nextDelay(bool stageAllowsEscalation)
  {
    if (_enabled && stageAllowsEscalation)
    {
      // By division, so the product is formed only when it cannot pass 2^32.
      uint32_t n = (uint32_t)_consecutive;
      uint32_t d = _max;
      if (_base < _max && (_step == 0 || n <= (_max - _base) / _step))
        d = _base + n * _step;
      if (d < _max)
        _consecutive++; // at the cap it stops counting, so the int never wraps
      return d;
    }
    return _base;
  }

private:
  uint32_t _base, _step, _max;
  bool _enabled = true;
  int _consecutive = 0;
};

/*  Per-side budgets of correction trials, consumed by completed trials on that side. An error under
    budget repeats the trial without consuming any. */
class CorrectionPolicy
{
public:
  void configure(int leftBudget, int rightBudget)
  {
    _leftBudget = leftBudget;
    _rightBudget = rightBudget;
  }

  bool shouldRepeat(bool correctIsRight) const
  {
    return correctIsRight ? (_advancedRight < _rightBudget)
                          : (_advancedLeft < _leftBudget);
  }

  void onAdvance(bool correctIsRight)
  {
    if (correctIsRight)
      _advancedRight++;
    else
      _advancedLeft++;
  }

private:
  int _leftBudget = 0, _rightBudget = 0;
  int _advancedLeft = 0, _advancedRight = 0;
};

/* ==== 7. Trial runner ==== */
/* What a task adds to the shared loop. Pool mode passes none and gets the plain semantics. */
struct TrialPolicy
{
  AntiBiasSelector *selector = nullptr;   // nullptr -> fixed pool, no bias estimate
  AbstentionPenalty *abstention = nullptr;// nullptr -> flat lazyRatDelay
  CorrectionPolicy *correction = nullptr; // nullptr -> advance on any completed trial
};

enum TrialOutcome
{
  OUTCOME_CORRECT,   // held the correct well, or correctly withheld on a no-go
  OUTCOME_HOLD_FAIL, // poked the correct well but failed to hold it
  OUTCOME_ERROR      // wrong well, no response, or responded on a no-go
};

inline unsigned long outcomeDelay(TrialOutcome outcome, const TaskParams &p)
{
  if (outcome == OUTCOME_CORRECT)
    return p.standardITI;
  if (outcome == OUTCOME_HOLD_FAIL)
    return p.noPokeHoldTimeout;
  return p.errorDelay;
}

/* Open this trial's fluid line for its own type's volume. */
inline void deliverReward(const TrialType &trial, const TaskParams &, TrialClock &clock)
{
  int fluidPin = Fluids[trial.rewardIndex];
  int fluidDuration = trial.rewardTime;

  emitStrobe(clock, trial.fluidEventCode); // log fluid delivery
  digitalWrite(fluidPin, HIGH);            // open fluid solenoid
  delay(fluidDuration);                    // hold open
  digitalWrite(fluidPin, LOW);             // close fluid solenoid
  emitStrobe(clock, trial.stopFluidCode);  // log fluid stop
}

/*  Poll the wells and classify the outcome.

    A simultaneous L/R break goes right on an even count of completed trials and left on an odd one.
    Not a coin flip: trial selection must be the RNG's only consumer, so a seed replays the same
    order whatever the animal does. */
inline TrialOutcome checkResponse(const TrialType &trial, const TaskParams &p,
                                  TrialClock &clock, TrialPolicy *policy,
                                  int completedTrials)
{
  if (trial.isGo)
  {
    unsigned long pollStart = millis();
    int pokedWell = SENTINEL;
    // With no policy the tie is always right: alternating would turn a correct double break on a
        // one-sided pool into an error every other trial.
    bool rightFirst = (policy != nullptr) ? (completedTrials % 2 == 0) : true;

    while (millis() - pollStart < p.fluidWellPoll)
    { // 1. Poll both wells (tie broken by the order above)
      int rRead = digitalRead(rightWell);
      int lRead = digitalRead(leftWell);
      if (rRead == LOW && lRead == LOW)
        pokedWell = rightFirst ? rightWell : leftWell;
      else if (rRead == LOW)
        pokedWell = rightWell;
      else if (lRead == LOW)
        pokedWell = leftWell;

      if (pokedWell != SENTINEL)
      {
        emitStrobe(clock, pokedWell == rightWell ? BF_WATER_POKE_R : BF_WATER_POKE_L);
        if (policy && policy->selector) // the expressed side feeds the bias estimate
          policy->selector->recordChoice(pokedWell == rightWell);
        break;
      }
      delay(p.pollingRate);
    }

    if (pokedWell == SENTINEL)
    { // An omission has no response strobe, so this is its outcome.
      emitStrobe(clock, BF_RESP_OMIT);
      return OUTCOME_ERROR; // 2. No response within the window
    }

    if (pokedWell != trial.correctWell)
    {
      emitStrobe(clock, pokedWell == rightWell ? BF_WATER_POKE_ERROR_R : BF_WATER_POKE_ERROR_L);
      return OUTCOME_ERROR; // Wrong well
    }

    if (!verifySensor(pokedWell, p.fluidWellHold, p.pollingRate))
    { // 3. Correct well -- verify the hold
      emitStrobe(clock, pokedWell == rightWell ? BF_WATER_UNPOKE_EARLY_R : BF_WATER_UNPOKE_EARLY_L);
      return OUTCOME_HOLD_FAIL;
    }

    emitStrobe(clock, BF_CORRECT);  // the outcome, before the fluid it earns
    deliverReward(trial, p, clock); // 4. Held -- deliver reward
    while (digitalRead(pokedWell) == LOW) // Await well unpoke
      delay(p.pollingRate);
    emitStrobe(clock, pokedWell == rightWell ? BF_WATER_UNPOKE_R : BF_WATER_UNPOKE_L);
  }
  else
  {
    unsigned long pollStart = millis(); // NO-GO -> poll both wells for nogoWellPoll
    while (millis() - pollStart < p.nogoWellPoll)
    {
      // The same two strobes as a go trial's wrong well: the response, then the outcome.
      if (digitalRead(rightWell) == LOW)
      {
        emitStrobe(clock, BF_WATER_POKE_R);
        emitStrobe(clock, BF_WATER_POKE_ERROR_R);
        return OUTCOME_ERROR; // Responded on a no-go
      }
      if (digitalRead(leftWell) == LOW)
      {
        emitStrobe(clock, BF_WATER_POKE_L);
        emitStrobe(clock, BF_WATER_POKE_ERROR_L);
        return OUTCOME_ERROR; // Responded on a no-go
      }
      delay(p.pollingRate);
    }
    emitStrobe(clock, BF_WATER_POKE_NONE); // Correctly withheld
  }

  return OUTCOME_CORRECT;
}

/*  Run one trial, emitting its timeline in order and exactly one outcome code. False when the caller
    should present it again: an abort, or an error under the correction budget. */
inline bool runTrial(const TrialType &trial, TaskParams &p, TrialClock &clock,
                     TrialPolicy *policy, int completedTrials)
{
  digitalWrite(trial.odorPin, HIGH); // 1. Prime the correct odor
  delay(p.primingDelay);             // 2. Fixed priming delay (controlled latency)
  digitalWrite(trialLight, HIGH);    // 3. Trial light on
  emitStrobe(clock, BF_LIGHTS_ON);

  unsigned long waitStart = millis();
  while (digitalRead(odorPort) == HIGH)
  { // 4. Await the odor poke
    if (millis() - waitStart >= p.odorPortTimeout)
    {
      digitalWrite(trialLight, LOW);
      digitalWrite(trial.odorPin, LOW);
      emitStrobe(clock, BF_LAZY_RAT);
      emitStrobe(clock, BF_LIGHTS_OFF);
      if (policy && policy->selector && trial.isGo)
        policy->selector->recordAbstention(trial.correctWell == rightWell);
      if (policy && policy->abstention)
        delay(policy->abstention->nextDelay(escalationArmed(p, completedTrials)));
      else
        delay(p.lazyRatDelay);
      return false; // Error 1: failed to initiate in time
    }
    delay(p.pollingRate);
  }
  emitStrobe(clock, BF_ODOR_POKE);
  // The escalator is not reset here: only a completed correct trial defuses it.

  if (!verifySensor(odorPort, p.odorPokeHold, p.pollingRate))
  { // 5. Verify the pre-odor hold
    digitalWrite(trialLight, LOW);
    digitalWrite(trial.odorPin, LOW);
    emitStrobe(clock, BF_ODOR_UNPOKE_EARLY);
    emitStrobe(clock, BF_LIGHTS_OFF);
    if (policy && policy->selector && trial.isGo) // poke-and-bail still counts as not-engaging
      policy->selector->recordAbstention(trial.correctWell == rightWell);
    delay(p.noPokeHoldTimeout);
    return false; // Error 2: didn't hold before the vac closed
  }

  emitStrobe(clock, trial.odorOnCode); // Trial-specific odor on
  digitalWrite(vac, HIGH);             // 6. Close the N.O.V., directing odor to the rat

  if (!verifySensor(odorPort, p.odorPokeHold, p.pollingRate))
  { // 7. Verify the odor-sampling hold
    digitalWrite(trialLight, LOW);
    digitalWrite(trial.odorPin, LOW);
    digitalWrite(vac, LOW);
    emitStrobe(clock, BF_ODOR_UNPOKE_EARLY_SAMPLING);
    emitStrobe(clock, BF_LIGHTS_OFF);
    if (policy && policy->selector && trial.isGo)
      policy->selector->recordAbstention(trial.correctWell == rightWell);
    delay(p.noPokeHoldTimeout);
    return false; // Error 3: didn't sample long enough
  }

  digitalWrite(trial.odorPin, LOW); // 8. Odor off, open the vac
  digitalWrite(vac, LOW);
  emitStrobe(clock, BF_ODOR_OFF);

  while (digitalRead(odorPort) == LOW) // 9. Await the unpoke
    delay(p.pollingRate);
  emitStrobe(clock, BF_ODOR_UNPOKE);

  digitalWrite(trialLight, LOW);
  emitStrobe(clock, BF_LIGHTS_OFF);
  TrialOutcome outcome = checkResponse(trial, p, clock, policy, completedTrials); // 10. Outcome
  delay(outcomeDelay(outcome, p));                                               // 11. Its delay

  if (outcome == OUTCOME_CORRECT)
  {
    if (policy && policy->abstention)
      policy->abstention->reset(); // only a completed CORRECT trial clears it
    return true;
  }

  /*  An error under this side's correction budget repeats the trial. Without a correction policy any
      completed trial advances, and a no-go row, having no side, never repeats. */
  if (policy && policy->correction && trial.isGo)
    return !policy->correction->shouldRepeat(trial.correctWell == rightWell);
  return true;
}

/* Opens every trial, before the odor is primed: TRIAL_START, the side it rewards, and its row. */
inline void emitTrialHeader(TrialClock &clock, const TrialType &trial)
{
  emitStrobe(clock, BF_TRIAL_START);
  if (!trial.isGo)
    emitStrobe(clock, BF_TRIAL_NO_GO);
  else
    emitStrobe(clock, trial.correctWell == rightWell ? BF_TRIAL_GO_RIGHT : BF_TRIAL_GO_LEFT);
  emitStrobe(clock, trial.typeCode);
}

/* Closes every trial, after its ITI or penalty: INVALID_TRIAL when it comes back, then END_TRIAL. */
inline void emitTrialFooter(TrialClock &clock, bool repeats)
{
  if (repeats)
    emitStrobe(clock, BF_INVALID_TRIAL);
  emitStrobe(clock, BF_END_TRIAL);
}

#endif // BEHAVIOR_BOX_H
