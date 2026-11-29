# Local Suite 9.0

Local Suite 9.0 requires the **9.0 main resource bundle**. The installer shows the application version, minimum bundle and detected bundle for each component. Existing custom protocols and structure names carry forward through the update.

### Head and neck

- The head and neck atlas was qualified separately by anatomical group in 12 public participants. The initial release can use the measured fields for eyes and lenses, orbits, hypopharynx and mirrored cochlea segmentation. The cartilage task keeps its usual field. Each cropped TS prediction is checked for the requested labels and proximity to the crop boundary. Coverage in the 35-case cohort is being evaluated.

- Head and Neck AUTO now delivers the Simple protocol, including bilateral cochleae, lips, oral cavity, mandible, temporomandibular joints, larynx, pharyngeal constrictors, submandibular glands, the nodal union, Cubero parotids, trachea and thyroid. Advanced also delivers the inner ears and the individual cervical levels. The cervical-level switch is orange and includes a review notice.
- The mandible from CADS 558 supplies the temporomandibular joint construction. The larynx combines the suite's thyroid and cricoid cartilage and airway construction with the CADS 558 arytenoids, glottis and supraglottis within the existing hyoid and cricoid limits. The outer thyroid cartilage constrains anterior and anterolateral additions.
- Cubero supplies the submandibular glands, pharyngeal constrictors, brainstem, oral cavity and lips in head and neck. The suite applies its standard parenchymal smoothing to each Cubero parotid and then removes overlap with available mandible, skull and C1–C3 masks. In head and neck, Cubero supplies the optic nerves. TotalSegmentator supplies the eyes and lenses in a 15 mm crop. The two sources can overlap by a few voxels where nerve and eye meet. In the Cranial protocol TotalSegmentator also supplies the optic nerves. Simple and AUTO skip `headneck_muscles`. The Advanced STUDY includes the sternocleidomastoid, platysma and anterior, middle and posterior scalenes on each side, for ten contours in total. The task uses both networks with the native localizer. Buti supplies the optic chiasm when the brain is in the field. In the Cranial protocol it also supplies the brainstem.
- Advanced previously delivered 11 structures from the head muscles task, including the tongue, digastric and masticatory muscles. Choose that task in Custom to include individual structures. Custom also offers Cubero and CADS 558 outputs with the comparison suffixes `_cub` and `_558`.
- The Cranial preset now skips the craniofacial network previously filtered at export. In cranial-only AUTO, dental, sinus, mandibular and temporomandibular outputs from that network are available through Custom.
- When the superior sternal landmark is present, the cervical and lower esophagus are written as two disjoint structures. A series missing the landmark retains the whole esophagus.

### Processing, chest, pelvis and editing

- Run Now offers Auto and Custom. Auto uses the workstation’s saved processing effort. In Custom, the operator can change the effort for one series. All six effort levels keep the tasks and structures requested for the STUDY. On CT, Light runs TotalSegmentator’s native `--fastest` network at 6 mm and Medium runs native `--fast` at 3 mm. Effort also controls contour finishing. Resource fallback preserves the selected effort.
- On CT, Maximum (the factory default) and Ultra retain the usual anatomical field. Extra and lower effort levels can use additional regional crops when the task supports them. MRI keeps its existing anatomical fields at every effort level. In thoracic and liver SBRT, the chest wall calculation retains both the thoracic and abdominal cavity masks.
- Thoracic protocols can include the MOOSE left ventricle from a heart-guided crop. Choosing Prostate in Custom enables CADS 556 on a pelvic crop. The STUDY includes both seminal vesicles in a single structure, `SeminalVes_ai`. For `ProstaticArea_ai`, the suite takes the union of the TotalSegmentator and CADS 556 gland contours before applying its contour finishing once. The ROI observation identifies the contributing models. The operator can switch the task off. Routine pelvic AUTO keeps its existing selection.
- CT segmentation by click is available for review in the contour editor. Inspect the preview before applying it. On slower CPUs, each click can take several minutes. The preview can be cancelled. GPU latency depends on the workstation and can be measured with the supplied benchmark. Saved drafts require medical review.
- When both outputs are requested, the STUDY is delivered first. The FULL reuses its contour geometry and adds eligible structures from the selected tasks. When anatomical sources compete, the FULL retains the clinical ROI chosen for the STUDY. If none was chosen, it distinguishes the source masks by suffix. Workstation diagnostics include per-task crop and processing measurements.

## Reproduce the installer

Use the public SETUP for version 8.30.21 and Python 3.12.10 for Windows x64 with zlib 1.3.1. Run this command in the recipe directory.

```powershell
python rebuild.py RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v8.30.21.zip RADIOTERAPIA_AI_LOCAL_SUITE_SETUP_v9.0.zip
```
