/*  BoxUtility.h -- the box utility: direct control, priming and the self-test. This is the logic;
    the box's channels come from the generated UtilityChannels.h, and nothing here may name, count
    or pin one.

    Announces READY on boot, then does nothing until the app tells it to.

    COMMANDS (one a line, case-insensitive; an unknown one or a value out of range changes
    nothing; <ch> is the Rig page's channel name)
    - TOGGLE, PULSE, ON, OFF <ch>: a driven output is on as its drive says, never held HIGH
    - DUTY, HZ <ch> <n>: a PWM line's duty; a tone's pitch or a train's rate. Kept through OFF
    - SET PULSE=<ms>; ALLOFF; SELFTEST; STOP (aborts a self-test); STATUS?

    TELEMETRY, on every change and about every second. Values never contain spaces:
    STATUS mode=<idle|test> <output>=<0|1>... <output>.<duty|hz>=<n>... <input>=<1 if active>...
    pulse=<ms> test=<phase> step=<i/n> pass=<p/n>

    SAFETY: boot, self-test entry and exit, STOP and ALLOFF each turn every output off. NOTHING
    STARTS ON ITS OWN: animals are put into boxes while this runs, so a nose poke must never fire
    anything. */

#ifndef BOX_UTILITY_H
#define BOX_UTILITY_H

#include <BehaviorBox.h>

#ifndef BOX_UTILITY_HAS_TONE
#define BOX_UTILITY_HAS_TONE 0 // a table with no tone row links no tone()
#endif

/* Which group an output is tested and shown with: its channel-set role. */
enum BoxUtilGroup : uint8_t
{
  BOX_UTIL_STIMULUS,
  BOX_UTIL_REWARD,
  BOX_UTIL_CUE,
  BOX_UTIL_ROUTING
};

/* How an output is driven while it is on. */
enum BoxUtilDrive : uint8_t
{
  BOX_UTIL_LEVEL,
  BOX_UTIL_PWM,
  BOX_UTIL_TONE,
  BOX_UTIL_TRAIN
};

/* Each drive's setting: its default and the board's limits. */
#define BOX_UTIL_PWM_DUTY 255
#define BOX_UTIL_PWM_DUTY_MAX 255
#define BOX_UTIL_TONE_HZ 1000
#define BOX_UTIL_TONE_HZ_MIN 31
#define BOX_UTIL_TONE_HZ_MAX 65535
#define BOX_UTIL_TRAIN_HZ 20
#define BOX_UTIL_TRAIN_HZ_MIN 1
#define BOX_UTIL_TRAIN_HZ_MAX 100
#define BOX_UTIL_TRAIN_WIDTH_MS 5
/* A pulse must be shorter than the period, 1000 / hz, or the line is held
   HIGH; the width is fixed, so the fastest rate settles it for every rate. */
#if BOX_UTIL_TRAIN_WIDTH_MS >= 1000 / BOX_UTIL_TRAIN_HZ_MAX
#error "The test train's width must be shorter than the period of its fastest rate."
#endif

struct BoxUtilOutput
{
  const char *name;  // the command token and STATUS key: the Rig channel name
  const char *label; // what the operator calls it, for the console
  int pin;
  uint8_t group;     // BoxUtilGroup
  uint8_t drive;     // BoxUtilDrive
};

struct BoxUtilInput
{
  const char *name;
  const char *label;
  int pin;
  uint8_t activeHigh; // 0: active LOW (a broken IR beam), pulled up
};

#if !defined(BOX_UTILITY_OUTPUTS) || !defined(BOX_UTILITY_INPUTS) || !defined(BOX_UTILITY_LEVEL_CUE)
#error "No utility channel table: Ephymeris generates UtilityChannels.h from the Rig page. Build the folder the app generated."
#endif

namespace box_utility
{
const BoxUtilOutput outputs[] = BOX_UTILITY_OUTPUTS;
const int NUM_OUTPUTS = BOX_UTILITY_NUM_OUTPUTS;
/* A box with no inputs is given one sentinel row, so the array is legal; NUM_INPUTS counts real ones. */
const BoxUtilInput inputs[] = BOX_UTILITY_INPUTS;
const int NUM_INPUTS = BOX_UTILITY_NUM_INPUTS;

const int POLL_MS = 2;
const unsigned long HEARTBEAT_MS = 1000;
/* Long enough to hear a solenoid, short enough that a mis-click can't dump a
   reservoir. */
const int PULSE_MIN_MS = 10;
const int PULSE_MAX_MS = 5000;

bool isOpen[NUM_OUTPUTS];
uint16_t setting[NUM_OUTPUTS]; // a PWM duty, or a tone's or train's Hz; 0 for a level line
int pulseMs = 200;
bool testRunning = false;
CommandReader commands;
unsigned long lastStatus = 0;

const char *testPhase = "-";
int testStep = 0, testSteps = 0;
int testPassed = 0, testChecks = 0;

/* ---- channels ---------------------------------------------------------- */

/* The output whose name is the first `len` characters of `token`. */
int outputNamed(const char *token, size_t len)
{
  for (int i = 0; i < NUM_OUTPUTS; i++)
    if (strlen(outputs[i].name) == len && strncasecmp(token, outputs[i].name, len) == 0)
      return i;
  return -1;
}

int outputNamed(const char *token) { return outputNamed(token, strlen(token)); }

int countOf(uint8_t group)
{
  int n = 0;
  for (int i = 0; i < NUM_OUTPUTS; i++)
    if (outputs[i].group == group)
      n++;
  return n;
}

/* The output the self-test lights while any input is active, or -1. Never a tone or a train. */
const int LEVEL_CUE = BOX_UTILITY_LEVEL_CUE;

uint16_t defaultSetting(uint8_t drive)
{
  switch (drive)
  {
  case BOX_UTIL_PWM: return BOX_UTIL_PWM_DUTY;
  case BOX_UTIL_TONE: return BOX_UTIL_TONE_HZ;
  case BOX_UTIL_TRAIN: return BOX_UTIL_TRAIN_HZ;
  default: return 0;
  }
}

unsigned long trainSince[NUM_OUTPUTS]; // when each open train started

void setOutput(int i, bool open)
{
  // Restarting a running train mid-pulse would hold that pulse HIGH for a second width.
  if (open && isOpen[i] && outputs[i].drive == BOX_UTIL_TRAIN)
    return;
  isOpen[i] = open;
#if BOX_UTILITY_HAS_TONE
  if (outputs[i].drive == BOX_UTIL_TONE)
  {
    if (open) tone(outputs[i].pin, setting[i]);
    else noTone(outputs[i].pin);
    return;
  }
#endif
  if (open && outputs[i].drive == BOX_UTIL_PWM)
  {
    analogWrite(outputs[i].pin, setting[i]);
    return;
  }
  if (outputs[i].drive == BOX_UTIL_TRAIN)
    trainSince[i] = millis();
  digitalWrite(outputs[i].pin, open ? HIGH : LOW); // a train starts HIGH
}

/*  A train's level `elapsed` ms after it started HIGH: pulse j of each second rises at
    floor(j * 1000 / hz) ms. With hz <= 100 no product passes 10^5, so the board does no 64-bit
    division. */
static inline bool trainHigh(uint32_t elapsed, uint32_t hz, uint32_t width)
{
  if (hz == 0) return false;
  uint32_t ms = elapsed % 1000UL;
  uint32_t j = ((ms + 1UL) * hz - 1UL) / 1000UL; // the latest pulse to rise by `ms`
  return ms - (j * 1000UL) / hz < width;
}

/* Called on every poll, so a train's edges land within a poll interval. */
void stepTrains()
{
  for (int i = 0; i < NUM_OUTPUTS; i++)
    if (outputs[i].drive == BOX_UTIL_TRAIN && isOpen[i])
      digitalWrite(outputs[i].pin,
                   trainHigh((uint32_t)(millis() - trainSince[i]), setting[i],
                             BOX_UTIL_TRAIN_WIDTH_MS) ? HIGH : LOW);
}

/* ---- a timed output: one at a time, for PULSE and the self-test ----
   PULSE calibrates reward valves, so the time runs from the moment the output turns on and
   stepTimed() ends it, in the middle of printing STATUS too. */

int timedOutput = -1;           // the output on for a time, or -1
unsigned long timedFrom = 0;    // micros() it turned on
unsigned long timedUs = 0;      // for how long

void startTimed(int i, unsigned long ms)
{
  setOutput(i, true);
  timedOutput = i;
  timedFrom = micros();
  timedUs = ms * 1000UL;
}

void endTimed()
{
  if (timedOutput >= 0)
    setOutput(timedOutput, false);
  timedOutput = -1;
}

/* Every train's pin, and the timed output off once its time is up. */
void stepTimed()
{
  stepTrains();
  if (timedOutput >= 0 && micros() - timedFrom >= timedUs)
    endTimed();
}

/* ---- serial output that never holds an output on ----
   A print into a full 64-byte TX buffer blocks, and STATUS is many buffers long: it would stretch a
   PULSE or hold a laser on. So every byte goes through say(), which writes only what fits and
   steps the trains and the timed output while it waits. */

void say(const char *text)
{
  size_t left = strlen(text);
  while (left > 0)
  {
    stepTimed();
    int room = Serial.availableForWrite();
    if (room <= 0)
      continue;
    size_t n = left < (size_t)room ? left : (size_t)room;
    Serial.write(text, n);
    text += n;
    left -= n;
  }
}

/* say(), then the line ending, which println writes ("\r\n" on an AVR). */
void sayLine(const char *text)
{
  say(text);
  while (Serial.availableForWrite() < 2)
    stepTimed();
  Serial.println();
}

/* delay(), with the trains kept pulsing. */
void pause(unsigned long ms)
{
  unsigned long start = millis();
  while (millis() - start < ms)
  {
    stepTimed();
    delay(1);
  }
}

void setGroup(uint8_t group, bool open)
{
  for (int i = 0; i < NUM_OUTPUTS; i++)
    if (outputs[i].group == group)
      setOutput(i, open);
}

void allOff()
{
  timedOutput = -1;
  for (int i = 0; i < NUM_OUTPUTS; i++)
    setOutput(i, false);
}

/* LOW for a pulled-up beam, HIGH for an active-high input such as a lever. */
bool active(int input)
{
  return digitalRead(inputs[input].pin) == (inputs[input].activeHigh ? HIGH : LOW);
}

bool anyActive()
{
  for (int i = 0; i < NUM_INPUTS; i++)
    if (active(i))
      return true;
  return false;
}

/* ---- telemetry ----------------------------------------------------------- */

void reportStatus()
{
  char buf[BOX_UTILITY_STATUS_BYTES];
  int n = snprintf(buf, sizeof(buf), "mode=%s", testRunning ? "test" : "idle");
  for (int i = 0; i < NUM_OUTPUTS && n < (int)sizeof(buf); i++)
  {
    n += snprintf(buf + n, sizeof(buf) - n, " %s=%d", outputs[i].name, isOpen[i] ? 1 : 0);
    if (outputs[i].drive != BOX_UTIL_LEVEL && n < (int)sizeof(buf))
      n += snprintf(buf + n, sizeof(buf) - n, " %s.%s=%u", outputs[i].name,
                    outputs[i].drive == BOX_UTIL_PWM ? "duty" : "hz", (unsigned)setting[i]);
  }
  for (int i = 0; i < NUM_INPUTS && n < (int)sizeof(buf); i++)
    n += snprintf(buf + n, sizeof(buf) - n, " %s=%d", inputs[i].name, active(i) ? 1 : 0);
  if (n < (int)sizeof(buf))
    snprintf(buf + n, sizeof(buf) - n, " pulse=%d test=%s step=%d/%d pass=%d/%d",
             pulseMs, testPhase, testStep, testSteps, testPassed, testChecks);
  say("STATUS "); // emitStatus()'s shape, through say()
  sayLine(buf);
  lastStatus = millis();
}

/* Every wait inside the self-test polls for STOP. */
bool stopRequested() { return commands.poll() && strcasecmp(commands.line(), "STOP") == 0; }

/* Wait out the timed output. With `stoppable`, a STOP ends it at once and this returns false. */
bool waitTimed(bool stoppable)
{
  while (timedOutput >= 0)
  {
    if (stoppable && stopRequested())
    {
      endTimed();
      return false;
    }
    stepTimed();
    if (timedOutput < 0)
      break;
    unsigned long left = timedUs - (micros() - timedFrom);
    if (left >= 1000UL)
      delay(1);
    else
      delayMicroseconds((unsigned int)left);
  }
  return true;
}

bool waitOrStop(unsigned long ms)
{
  unsigned long start = millis();
  while (millis() - start < ms)
  {
    if (stopRequested())
      return false;
    pause(POLL_MS);
  }
  return true;
}

/* ---- the self-test: prose to the console, progress on STATUS ---- */

void note(const char *text) { sayLine(text); }

void noteChannel(const char *prefix, int i)
{
  say(prefix);
  say(outputs[i].label);
  say(" (");
  say(outputs[i].name);
  sayLine(")");
}

void beginPhase(const char *name, int steps)
{
  testPhase = name;
  testStep = 0;
  testSteps = steps;
  reportStatus();
}

void record(const char *what, bool ok)
{
  testChecks++;
  if (ok)
    testPassed++;
  say(ok ? "  [pass] " : "  [FAIL] ");
  sayLine(what);
  reportStatus();
}

/*  Fire every output of one group in turn; stimulus lines with the routing lines on, so that an odor
    reaches the port. */
bool cycle(uint8_t group, const char *phase, unsigned long onMs)
{
  int steps = countOf(group);
  if (steps == 0)
    return true;
  beginPhase(phase, steps);
  for (int i = 0; i < NUM_OUTPUTS; i++)
  {
    if (outputs[i].group != group)
      continue;
    testStep++;
    noteChannel("  ", i);
    if (group == BOX_UTIL_STIMULUS)
      setGroup(BOX_UTIL_ROUTING, true);
    startTimed(i, onMs);
    reportStatus();
    bool ok = waitTimed(true);
    if (group == BOX_UTIL_STIMULUS)
      setGroup(BOX_UTIL_ROUTING, false);
    reportStatus();
    if (!ok || !waitOrStop(300))
      return false;
  }
  return true;
}

bool testStimuli()
{
  if (countOf(BOX_UTIL_STIMULUS) == 0)
    return true;
  say("Stimulus lines: each fires for 500 ms");
  const char *joiner = " with ";
  for (int i = 0; i < NUM_OUTPUTS; i++)
    if (outputs[i].group == BOX_UTIL_ROUTING)
    {
      say(joiner);
      say(outputs[i].label);
      joiner = ", ";
    }
  note(countOf(BOX_UTIL_ROUTING) > 0 ? " on." : ".");
  if (!cycle(BOX_UTIL_STIMULUS, "stimuli", 500))
    return false;
  note("Stimulus lines: all fired. Confirm you heard or saw each one.");
  return true;
}

bool testRewards()
{
  if (countOf(BOX_UTIL_REWARD) == 0)
    return true;
  note("Reward lines: each opens for 500 ms.");
  if (!cycle(BOX_UTIL_REWARD, "rewards", 500))
    return false;
  note("Reward lines: all pulsed. Confirm fluid moved on each, at the well named.");
  return true;
}

/* Cues blink, each as its drive: a tone sounds, a train pulses. */
bool blinkGroup(uint8_t group, const char *phase, const char *prefix)
{
  int steps = countOf(group);
  if (steps == 0)
    return true;
  beginPhase(phase, steps * 6);
  for (int i = 0; i < NUM_OUTPUTS; i++)
  {
    if (outputs[i].group != group)
      continue;
    noteChannel(prefix, i);
    for (int b = 0; b < 3; b++) // on 400 ms, off 400 ms, three times
    {
      testStep++;
      startTimed(i, 400);
      reportStatus();
      if (!waitTimed(true))
        return false;
      testStep++;
      reportStatus();
      if (!waitOrStop(400))
        return false;
    }
  }
  return true;
}

bool testCues()
{
  if (!blinkGroup(BOX_UTIL_CUE, "cues", "Cue, six blinks: "))
    return false;
  if (countOf(BOX_UTIL_CUE) > 0)
    note("Cues: done. Confirm each blinked, sounded or pulsed.");
  return true;
}

/* A box with stimulus lines ran its routing lines with them; any other blinks them here. */
bool testRouting()
{
  if (countOf(BOX_UTIL_STIMULUS) > 0)
    return true;
  return blinkGroup(BOX_UTIL_ROUTING, "routing", "Routing line, six blinks: ");
}

/*  The one phase that passes or fails on its own: every input inactive at rest, then each active when
    the operator blocks or presses it. */
bool testSensors()
{
  if (NUM_INPUTS == 0)
    return true;
  beginPhase("sensors", NUM_INPUTS + 1);
  note("Sensors: leave every beam clear and every input untouched.");
  if (!waitOrStop(1200))
    return false;

  testStep = 1;
  bool rest = !anyActive();
  record("every sensor reads clear at rest", rest);
  if (!rest)
    note("  (a sensor reading active at rest usually means a swapped or dead sensor)");

  int light = LEVEL_CUE;
  for (int i = 0; i < NUM_INPUTS; i++)
  {
    testStep = 2 + i;
    reportStatus();
    say("Sensors: block or press the ");
    say(inputs[i].label);
    sayLine(" within 15 s.");
    unsigned long start = millis();
    bool activated = false;
    while (millis() - start < 15000)
    {
      if (active(i))
      {
        activated = true;
        break;
      }
      if (stopRequested())
        return false;
      // Confirmation at the box as well as on screen.
      if (light >= 0 && isOpen[light] != anyActive())
      {
        setOutput(light, !isOpen[light]);
        reportStatus();
      }
      pause(POLL_MS);
    }
    if (light >= 0)
      setOutput(light, false);
    record(inputs[i].label, activated);
    if (activated && !waitOrStop(400))
      return false;
  }
  return true;
}

void runSelfTest()
{
  testRunning = true;
  testPassed = 0;
  testChecks = 0;
  allOff();
  note("");
  note("=== Box self-test starting. STOP aborts at any point. ===");
  reportStatus();

  bool completed = testStimuli() && testRewards() && testCues() && testRouting() && testSensors();

  allOff();
  testRunning = false;
  testPhase = completed ? "done" : "stopped";
  testStep = 0;
  testSteps = 0;
  note(completed ? "=== Self-test complete. ===" : "=== Self-test STOPPED. ===");
  char line[64];
  snprintf(line, sizeof(line), "    %d of %d automatic checks passed.", testPassed, testChecks);
  note(line);
  if (completed && testPassed < testChecks)
    note("    Re-seat the failed sensor's connector and run it again.");
  reportStatus();
}

/* ---- commands ------------------------------------------------------------- */

/* Times a reward valve for calibration, so it is not interruptible. */
void pulse(int i)
{
  startTimed(i, pulseMs);
  reportStatus();
  waitTimed(false);
  reportStatus();
}

/* A whole unsigned decimal, or -1, so a typo never reads as a duty of 0. */
long parseCount(const char *text)
{
  if (*text == '\0')
    return -1;
  long n = 0;
  for (; *text; text++)
  {
    if (*text < '0' || *text > '9' || n > 1000000L)
      return -1;
    n = n * 10 + (*text - '0');
  }
  return n;
}

/* Whether `n` is a setting this drive takes, by the verb that sent it. */
bool takes(uint8_t drive, bool dutyVerb, long n)
{
  if (dutyVerb)
    return drive == BOX_UTIL_PWM && n <= BOX_UTIL_PWM_DUTY_MAX;
  if (drive == BOX_UTIL_TONE)
    return n >= BOX_UTIL_TONE_HZ_MIN && n <= BOX_UTIL_TONE_HZ_MAX;
  if (drive == BOX_UTIL_TRAIN)
    return n >= BOX_UTIL_TRAIN_HZ_MIN && n <= BOX_UTIL_TRAIN_HZ_MAX;
  return false;
}

/*  DUTY <ch> <n> or HZ <ch> <n>, applied at once if the output is on. A running train goes LOW and on
    at its new rate, as if started one width ago, so no pulse outlasts its width. */
void setSetting(const char *args, bool dutyVerb)
{
  const char *space = strrchr(args, ' ');
  if (space == NULL)
    return;
  int i = outputNamed(args, (size_t)(space - args));
  long n = parseCount(space + 1);
  if (i < 0 || n < 0 || !takes(outputs[i].drive, dutyVerb, n))
    return;
  setting[i] = (uint16_t)n;
  if (isOpen[i] && outputs[i].drive == BOX_UTIL_TRAIN)
  {
    trainSince[i] = millis() - BOX_UTIL_TRAIN_WIDTH_MS;
    digitalWrite(outputs[i].pin, LOW);
  }
  else if (isOpen[i])
    setOutput(i, true);
  reportStatus();
}

void handle(const char *line)
{
  if (strcasecmp(line, "ALLOFF") == 0)
  {
    allOff();
    reportStatus();
    return;
  }
  if (strcasecmp(line, "SELFTEST") == 0)
  {
    runSelfTest();
    return;
  }
  if (strcasecmp(line, "STATUS?") == 0)
  {
    reportStatus();
    return;
  }
  if (strncasecmp(line, "SET PULSE=", 10) == 0)
  {
    int ms = atoi(line + 10);
    if (ms >= PULSE_MIN_MS && ms <= PULSE_MAX_MS)
    {
      pulseMs = ms;
      reportStatus();
    }
    return;
  }
  if (strncasecmp(line, "DUTY ", 5) == 0)
  {
    setSetting(line + 5, true);
    return;
  }
  if (strncasecmp(line, "HZ ", 3) == 0)
  {
    setSetting(line + 3, false);
    return;
  }

  const char *space = strchr(line, ' ');
  if (space == NULL)
    return; // STOP while idle, or anything unrecognised
  int i = outputNamed(space + 1);
  if (i < 0)
    return;

  if (strncasecmp(line, "TOGGLE ", 7) == 0)
  {
    setOutput(i, !isOpen[i]);
    reportStatus();
  }
  else if (strncasecmp(line, "PULSE ", 6) == 0)
    pulse(i);
  else if (strncasecmp(line, "ON ", 3) == 0)
  {
    setOutput(i, true);
    reportStatus();
  }
  else if (strncasecmp(line, "OFF ", 4) == 0)
  {
    setOutput(i, false);
    reportStatus();
  }
}

/* ---- the sketch ----------------------------------------------------------- */

void setup()
{
  initBoxHardware(); // parks the sync line LOW too
  // Then this box's own table, which has the last word.
  for (int i = 0; i < NUM_OUTPUTS; i++)
  {
    pinMode(outputs[i].pin, OUTPUT);
    setting[i] = defaultSetting(outputs[i].drive);
    setOutput(i, false);
  }
  for (int i = 0; i < NUM_INPUTS; i++)
    pinMode(inputs[i].pin, inputs[i].activeHigh ? INPUT : INPUT_PULLUP);
  Serial.begin(BOX_BAUD_RATE);

  // Opening the port is what reset the board, so the host is already listening.
  delay(50);
  sayLine("READY");
  note("BOX Utility. SELFTEST for the full check, or drive channels directly.");
  reportStatus();
}

void loop()
{
  if (commands.poll())
    handle(commands.line());
  // A heartbeat, so an app that connects late still learns the state.
  if (millis() - lastStatus >= HEARTBEAT_MS)
    reportStatus();
  pause(POLL_MS);
}

} // namespace box_utility

#endif // BOX_UTILITY_H
