# Upande Stores

A Frappe app with stores customizations for Upande ERPNext sites.

Right now it holds one customization: the **MOLFM27 Fertilizer Application ticket** on Material Request. It turns a fertilizer requisition into the paper ticket, adds an HOD technical-authorization step to the approval workflow, and records the sign-offs.

## Requirements

- Frappe and ERPNext v16. No other Upande app is needed.
- An **Item Group named "Fertilizer"**. Items in it, or in a group under it, make a request a fertilizer requisition. Without it, the app installs but stays out of the way.
- For the HOD step: an active **Material Request workflow** with a Material Issue route from Draft (or Rejected) to *Pending Approval*, and the **HOD** role. If either is missing, the app installs anyway and prints why the step was not added.
- Optional: the Employee field **Is HOD** (`custom_is_hod`, from upande_hr). Without it, any user with the HOD role can authorize.

### Blocks

The ticket is for one block. What a block is depends on the site:

| Site | Block links to | Farm | Crop | Area (ha) | Cost center |
|---|---|---|---|---|---|
| upande_production installed | its **Production Unit** | from the block | from the block | from the block | from the block |
| without upande_production | ERPNext **Location** (Assets) | the block's parent location | typed in | typed in | the request's own |

Without upande_production, set up blocks as a Location tree, with farms as group locations and blocks inside them.

This is decided when the app is first installed on a site, and it stays that way. Installing upande_production later does not move existing requests from Locations to Production Units.

## Install

```bash
bench get-app https://github.com/0nserio/Upande-Stores-Customizations.git
bench --site <site> install-app upande_stores
```

On Frappe Cloud, add the app from this GitHub repository to the bench group, deploy, then install it on the site.

Install and every migrate then:

- create or update the 48 ticket custom fields on Material Request, Material Request Item and Item (made in code, fitted to the site's blocks)
- create the **MOLFM27 Fertilizer Advice** print format and the **Input Issuance Record** report
- add the HOD step to the Material Request workflow, if the site is ready for it (see Requirements)

After installing, tick **Is HOD** on each department head's Employee record in HR. They also need a user login and the HOD role.

## How it works

A Material Request becomes a fertilizer request when any item is in the Fertilizer item group. The ticket section then shows, and saving needs:

- Purpose **Material Issue**, with fertilizer items only
- one **Block** (not a group) and the **Department** responsible
- Location, Crop Stage and Operator
- at least one tick under Equipment, Method of Application and Type of Application (Equipment "Others" needs a description)

Farm, Crop, Area (ha), App Week, the rate per ha on each row and the block's cost center fill in on their own.

### Workflow

```
Draft --Submit for Approval--> Pending HOD Authorization --Authorize--> Pending Approval --Approve--> Approved
                                                         --Reject-->    Rejected
```

Other Material Issue requests keep going straight from Draft to Pending Approval.

- **Who can authorize:** Authorize and Reject show only to the employees ticked **Is HOD** in the request's department. If nobody in that department is ticked, any HOD-role user can act.
- **Who can approve:** whoever authorized a request cannot also approve it in the stores.
- **Department routing:** this works alongside upande_core's department routing. Fertilizer requests always take the HOD route.

### Sign-offs

| Paper sign-off | Recorded when |
|---|---|
| Prepared by | the request is created |
| Authorized by | the department HOD takes **Authorize** |
| Issued by | a Stock Entry against the request is submitted (cleared if it is cancelled) |
| Collected by | a supervisor clicks **Fertilizer Ticket → Mark Collected** |
| Application date | a supervisor clicks **Fertilizer Ticket → Mark Applied** |

## Managing the HOD step by hand

```bash
bench --site <site> execute upande_stores.fertilizer_workflow.install   # add it, or update its conditions
bench --site <site> execute upande_stores.fertilizer_workflow.remove    # take it out
```

`remove` refuses while any request is still *Pending HOD Authorization*. Once it has run, migrate no longer adds the step back; running `install` again turns that back on.

## Moving from the upande_production version

This feature started as uncommitted changes inside upande_production. On a site that has that version, remove those files and the `hooks.py` changes from upande_production before installing this app. Otherwise the form buttons show twice, and the print format and report end up owned by two apps.

The custom fields and the site's workflow can stay as they are. This app takes them over unchanged.

## Tests

```bash
cd frappe-bench/sites
../env/bin/python -m unittest upande_stores.tests.test_fertilizer_ticket -v
```

The tests need no database.
