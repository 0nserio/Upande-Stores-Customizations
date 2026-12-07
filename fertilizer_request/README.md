# Fertilizer Request (MOLFM27) on Material Request

Turns a Material Request for fertilizer into the paper **MOLFM27 Fertilizer Application ticket**, with its sign-offs recorded in ERPNext.

These files are an add-on to the `upande_production` Frappe app. They do not run on their own: they use its Production Unit doctype (the blocks) and its ISO-week helper (`production/logic/weeks.py`).

## What it does

A Material Request becomes a fertilizer request when any of its items is in the **Fertilizer** item group (or a group under it). The ticket section then shows on the form, and on save the request must:

- be a **Material Issue** and contain fertilizer items only
- name one **Block** (not a group) and the **Department** responsible
- have Location, Crop Stage and Operator filled in
- tick at least one option under Equipment, Method of Application and Type of Application (Equipment "Others" needs a description)

Farm, Crop, Area (ha) and App Week fill in on their own, as do the rate per ha on each row and the block's cost center.

### Sign-offs

| Paper sign-off | Recorded when |
|---|---|
| Prepared by | the request is created |
| Authorized by | the department HOD takes the **Authorize** workflow action |
| Issued by | a Stock Entry against the request is submitted (cleared if it is cancelled) |
| Collected by | a supervisor clicks **Fertilizer Ticket → Mark Collected** |
| Application date | a supervisor clicks **Fertilizer Ticket → Mark Applied** |

### Workflow

`fertilizer_workflow.py` adds an HOD step to the site's existing Material Request workflow, for fertilizer requests only:

```
Draft --Submit for Approval--> Pending HOD Authorization --Authorize--> Pending Approval --Approve--> Approved
                                                         --Reject-->    Rejected
```

Other Material Issue requests keep going straight from Draft to Pending Approval.

- **Who can authorize:** Authorize and Reject show only to employees HR has ticked **Is HOD** (`custom_is_hod` on Employee) in the request's department. If nobody is ticked in that department, any user with the HOD role can act.
- **Who can approve:** whoever authorized a request cannot also approve it in the stores.

Also included:

- **MOLFM27 Fertilizer Advice**: a print format for Material Request
- **Input Issuance Record**: a script report on Stock Entry

## Files

```
hooks.patch                                   additions to upande_production/hooks.py
upande_production/
  fixtures/custom_field_fertilizer.json       the 48 custom fields (Material Request, Material Request Item, Item)
  production/logic/fertilizer.py              validation, sign-offs, Stock Entry hooks
  production/logic/fertilizer_workflow.py     installs/removes the HOD workflow step
  production/print_format/molfm27_fertilizer_advice/
  production/report/input_issuance_record/
  production/tests/test_fertilizer_ticket.py  unit tests (no database needed)
  public/js/material_request_fertilizer.js    form behaviour and sign-off buttons
```

## Installing into upande_production

The site needs an active **Material Request workflow** with a Material Issue route from Draft to Pending Approval, and an **Item Group called "Fertilizer"**.

1. Copy the `upande_production/` folder over the app, so each file lands at the same path in `apps/upande_production/`.
2. Apply the hooks changes from the app folder:
   ```bash
   cd apps/upande_production
   git apply /path/to/fertilizer_request/hooks.patch
   ```
   If the patch no longer applies, add its four parts to `hooks.py` by hand: `doctype_js` for Material Request, the `Material Request` and `Stock Entry` entries in `doc_events`, the `FERTILIZER_TICKET_FIELDS` list, and `*FERTILIZER_TICKET_FIELDS` in the Custom Field fixture filter.
3. Merge the custom fields into the app's fixture, so `bench migrate` installs them:
   ```bash
   python3 -c "import json; p='upande_production/fixtures/custom_field.json'; a=json.load(open(p)); b=json.load(open('upande_production/fixtures/custom_field_fertilizer.json')); n={r['name'] for r in a}; json.dump(a+[r for r in b if r['name'] not in n], open(p,'w'), indent=1, sort_keys=True)"
   rm upande_production/fixtures/custom_field_fertilizer.json
   ```
4. Migrate, then add the HOD step to the site's workflow:
   ```bash
   bench --site <site> migrate
   bench --site <site> execute upande_production.production.logic.fertilizer_workflow.install
   ```
   `install` is safe to run more than once. On a site that already has the HOD step, it updates the HOD conditions. To take the step out again, run `...fertilizer_workflow.remove`. It refuses while any request is still Pending HOD Authorization.
5. In HR, tick **Is HOD** on each department head's Employee record, and make sure they have a user login and the HOD role.

## Tests

```bash
cd sites
../env/bin/python -m unittest upande_production.production.tests.test_fertilizer_ticket -v
```
