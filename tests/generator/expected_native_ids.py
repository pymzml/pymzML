"""The native IDs a generated file must hold, in file order, by format.

Written out by hand from the PSI-MS definitions (children of MS:1000767;
``custom`` follows none), and not used by the generator, so that the generator
tests and the access journeys don't share its assumptions.
"""

NATIVE_IDS = {
    "thermo": [
        "controllerType=0 controllerNumber=1 scan=1",
        "controllerType=0 controllerNumber=1 scan=2",
        "controllerType=0 controllerNumber=1 scan=3",
        "controllerType=0 controllerNumber=1 scan=4",
        "controllerType=0 controllerNumber=1 scan=5",
    ],
    "thermo_two_controllers": [
        "controllerType=0 controllerNumber=1 scan=1",
        "controllerType=0 controllerNumber=1 scan=2",
        "controllerType=0 controllerNumber=1 scan=3",
        "controllerType=4 controllerNumber=1 scan=1",
        "controllerType=4 controllerNumber=1 scan=2",
    ],
    "wiff": [
        "sample=1 period=1 cycle=1 experiment=1",
        "sample=1 period=1 cycle=1 experiment=2",
        "sample=1 period=1 cycle=2 experiment=1",
        "sample=1 period=1 cycle=2 experiment=2",
        "sample=1 period=1 cycle=3 experiment=1",
    ],
    "bruker_tdf": [
        "frame=1 scan=1",
        "frame=1 scan=2",
        "frame=2 scan=1",
        "frame=2 scan=2",
        "frame=3 scan=1",
    ],
    "waters": [
        "function=1 process=0 scan=1",
        "function=2 process=0 scan=1",
        "function=1 process=0 scan=2",
        "function=2 process=0 scan=2",
        "function=1 process=0 scan=3",
    ],
    "scan_number_only": ["scan=1", "scan=2", "scan=3", "scan=4", "scan=5"],
    "peak_list": ["index=0", "index=1", "index=2", "index=3", "index=4"],
    "custom": [
        "CustomID=1 suffix",
        "CustomID=2 suffix",
        "CustomID=3 suffix",
        "CustomID=4 suffix",
        "CustomID=5 suffix",
    ],
}
