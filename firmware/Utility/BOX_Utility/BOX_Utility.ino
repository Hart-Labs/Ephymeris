/*  BOX Utility -- direct control, priming and the self-test, driven from Debug Mode; also the
    firmware every idle box rests on.

    The logic is in BoxUtility.h; this box's channels are in the generated UtilityChannels.h. For
    a rewired box change the Rig page, not this file. */

#include "TaskPins.h"        // GENERATED: this rig's pins and strobe codes. First.
#include "UtilityChannels.h" // GENERATED: this rig's outputs and beams, by name.
#include <BehaviorBox.h>
#include <BoxUtility.h>

void setup() { box_utility::setup(); }

void loop() { box_utility::loop(); }
