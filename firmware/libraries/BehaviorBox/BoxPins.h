/*  BoxPins.h -- where every channel is on the box as built.

    Every definition is guarded: a generated TaskPins.h included BEFORE <BehaviorBox.h> overrides
    it.

    THE PIN NUMBERS ARE NOT MONOTONIC past odor line 6. Never compute a pin from an index. */

#ifndef BOX_PINS_H
#define BOX_PINS_H

/* ---- IR sensors ---------------------------------------------------------- */
#ifndef BOX_PIN_ODOR_PORT
#define BOX_PIN_ODOR_PORT 2
#endif
#ifndef BOX_PIN_RIGHT_WELL
#define BOX_PIN_RIGHT_WELL 3
#endif
#ifndef BOX_PIN_LEFT_WELL
#define BOX_PIN_LEFT_WELL 4
#endif

/* ---- Trial light & normally-open vacuum ---------------------------------- */
#ifndef BOX_PIN_TRIAL_LIGHT
#define BOX_PIN_TRIAL_LIGHT 36
#endif
#ifndef BOX_PIN_VACUUM
#define BOX_PIN_VACUUM 40
#endif

/* ---- Sync out: the electrical twin of every strobe ------------------------ */
/*  One pulse per strobe, into one digital input of the recording controller. The rising edge is the
    event's time on the recording clock; what it was is the serial line, matched by order.

    -1 compiles the pulse out. Never 13 (the bootloader blinks it on reset, which the recording
    would log), 0/1 (serial) or 50-53 (SPI). */
#ifndef BOX_PIN_SYNC_OUT
#define BOX_PIN_SYNC_OUT 49
#endif
/*  Width, and the LOW time before the next pulse (us). 500 is 10 samples at 20 kS/s. Two pulses with
    no gap are one edge, which would match every later event one strobe late. */
#ifndef BOX_SYNC_PULSE_US
#define BOX_SYNC_PULSE_US 500
#endif
#ifndef BOX_SYNC_GAP_US
#define BOX_SYNC_GAP_US 200
#endif

/* ---- Solenoid banks ------------------------------------------------------ */
/* The size of the tables below: a box has the lines it has. */
#ifndef BOX_NUM_ODORS
#define BOX_NUM_ODORS 12
#endif
#ifndef BOX_NUM_FLUIDS
#define BOX_NUM_FLUIDS 4
#endif

#ifndef BOX_ODOR_PINS
#define BOX_ODOR_PINS {22, 24, 26, 28, 30, 32, 23, 25, 27, 29, 31, 33}
#endif

/*  Fluid lines, in the order the reward index addresses them:
    { left 1, left 2, right 1, right 2 }. */
#ifndef BOX_FLUID_PINS
#define BOX_FLUID_PINS {42, 44, 46, 48}
#endif

/* ---- The names the trial runner and every sketch use --------------------- */
const int odorPort  = BOX_PIN_ODOR_PORT;
const int rightWell = BOX_PIN_RIGHT_WELL;
const int leftWell  = BOX_PIN_LEFT_WELL;

const int trialLight = BOX_PIN_TRIAL_LIGHT;
const int vac        = BOX_PIN_VACUUM;
const int syncOut    = BOX_PIN_SYNC_OUT;

const int NUM_ODORS  = BOX_NUM_ODORS;
const int NUM_FLUIDS = BOX_NUM_FLUIDS;

const int Odors[NUM_ODORS]   = BOX_ODOR_PINS;
const int Fluids[NUM_FLUIDS] = BOX_FLUID_PINS;

/* Indices into Fluids[], by name because the wrong one waters the wrong well. */
#define LEFT_WELL_FL_1  0
#define LEFT_WELL_FL_2  1
#define RIGHT_WELL_FL_1 2
#define RIGHT_WELL_FL_2 3
#define SENTINEL       -1

/*  Must match the app's `settings.defaultBaud`: a mismatch reports nothing and reads as a dead board. */
#ifndef BOX_BAUD_RATE
#define BOX_BAUD_RATE 115200
#endif

#endif // BOX_PINS_H
