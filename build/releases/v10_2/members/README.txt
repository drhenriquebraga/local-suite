Local Suite 10.2

This installer helps you assemble your own build from the open-source code of
Local Suite. Whoever assembles, changes or uses a build answers for it.
This is not medical software; it is code for teaching and research in machine
learning on DICOM images.

  1. Open this ZIP in Windows File Explorer.
  2. Open START_HERE_TO_INSTALL_LOCAL_SUITE.cmd and choose your language.
     You can also start the installer from an extracted folder. If your
     archive program hides the source, select the original ZIP when prompted.
  3. Choose what to do:

     Install / Update app on this machine   checks the installed dependencies.
                                           A compatible installation can update
                                           its code entirely offline. A first
                                           installation or missing dependencies
                                           require internet or a transfer ZIP.
     Offline machine: install from a       checks the complete package (bundle)
     package I brought                     you brought, then shows the terms
                                           and installs; nothing is downloaded
     Build offline packages for the        uses verified local files and fetches
     suite and selected plugins            any missing components
     Uninstall

Every option that swaps the code closes the app first, if it is open, and says
so in the log.

If this network reaches the update mirror but blocks GitHub, where the runtime
and the models come from, the installer stops before changing anything and
points to "Offline machine: install from a package I brought".

The preparer writes the ZIP directly to the selected destination. It checks
components available on this workstation and in the selected cache. A complete
local set can be packaged offline. Internet is needed for missing downloads.
The required space depends on the selection and on temporary files needed
for missing components. The log shows the estimate for each volume.

The public CT effort demonstration downloads with the dependencies and can
travel inside the offline suite package.

Local Suite is not a medical device, and every output is a draft that requires
physician review. When your selection introduces new terms, review them in the
installer and accept once to continue. The reader groups the software and the third-party models and
links to the authors' terms.
The PRV LAD Coronary is suite code (prv-lad-coronary, Dr. Henrique Braga, Apache-2.0) with no
trained weights, built on the MOOSE cardiac chambers (CC BY 4.0).
For the JHU pelvic model, MIT covers the code. The checkpoint release does
not state a separate weight licence. See the authors' terms:
  https://github.com/JHU-MICA/TwoStepMalePelvicCTSeg/releases/tag/models
The breast drainage levels use the MuscleMap muscle network (McKay et al., MIT, 100 MB).
The licence text is in data/LICENCA-MUSCLEMAP.txt.

Optional tools are included according to your selection. The destination
workstation requires its own operator consent before installing or updating.

If the preparer stops with an error, its log is kept in
%LOCALAPPDATA%\RadioterapiaAI\logs - the error screen says which file.

Local Suite has no regulatory clearance and no clinical validation. Automated
tests check software function only, not anatomical or clinical accuracy. Every
structure comes out as an UNAPPROVED
SUGGESTION; reviewing and approving remains a medical act, in the planning
system.

The interface is available in twelve languages and opens in English. The Terms
of Use and the licence texts are authoritative in their original language.
