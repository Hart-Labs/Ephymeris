/*  TaskTrials.h -- the shipped default. Ephymeris generates the real one from the profile's trial
    types.

    Odor 1 -> go RIGHT (sandalwood)
    Odor 3 -> go LEFT (orange extract)

    THE ORDER IS THE CONTRACT. Slot i is poolWeights[i] (PW<i+1>), rewardTimes[i] (RW<i+1>) and
    the header code BF_TRIAL_TYPE_<i+1>. Reordering the table alone silently re-weights, re-pays
    and renames every trial.

    Included AFTER <BehaviorBox.h>, whose TrialType it constructs. */

#ifndef TASK_TRIALS_H
#define TASK_TRIALS_H

/*  `kTrials` is read by the selectors and by runTrial(). NOT const: each row's
    reward volume is the profile's default and the START line overwrites it
    (applyRewardTimes, RW<slot+1>). Everything else in a row stays const. */
static TrialType kTrials[] = {
    TrialType(
        true,              // go trial
        Odors[0],          // odor line 1
        rightWell,         // correct response port
        RIGHT_WELL_FL_1,   // index into Fluids[]
        BF_ODOR_1_ON,      // stimulus onset
        BF_FLUID_R,        // reward delivered
        BF_STOP_FLUID_G_R, // reward line closed
        100,               // reward volume (ms open); RW1 overrides
        BF_TRIAL_TYPE_1    // the row's code in every trial header
        ),
    TrialType(
        true,
        Odors[2],          // odor line 3
        leftWell,
        LEFT_WELL_FL_1,
        BF_ODOR_3_ON,
        BF_FLUID_L,
        BF_STOP_FLUID_G_L,
        100,               // RW2 overrides
        BF_TRIAL_TYPE_2
        ),
};

static const int kTrialCount = (int)(sizeof(kTrials) / sizeof(kTrials[0]));

/*  The table cannot be longer than the arrays that index it -- poolWeights[],
    rewardTimes[] and the selector's two side lists are all BOX_MAX_TRIAL_TYPES
    long. Generated
    together, so this only fires on a hand edit; it fires at build time, which is
    the point. */
static_assert(kTrialCount <= BOX_MAX_TRIAL_TYPES,
              "more trial types than BOX_MAX_TRIAL_TYPES -- raise it in "
              "TaskPins.h, or the pool weights, the reward volumes and the "
              "side lists cannot address them all");
/*  And never more rows than the stream can name: TRIAL_TYPE_1..99 are the
    header codes the vocabulary keeps for them (BehaviorBox.h). */
static_assert(kTrialCount <= BOX_TRIAL_TYPE_LIMIT,
              "more trial types than TRIAL_TYPE codes -- the stream cannot name "
              "row 100");

#endif // TASK_TRIALS_H
