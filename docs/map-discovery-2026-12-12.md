# Finding organizations by what they do

The December 12, 2026 snapshot has 14,600 records in the default view at 4,911 coordinates. Of those records, 10,900 are in Great Britain. Switching on inferred records brings the total to 28,751 at 11,880 coordinates. Some points share a city center or a registered postcode district. Others lack precision information. Neither a pin nor its absence tells you whether people in a neighborhood can get help.

For example, select **Kansas City, MO, US** in the [map](../map.html). One record appears with the default filters. Including inferred records adds 22. Duplicate names mean this does not establish that 23 separate organizations are active. Kansas City, Kansas has a separate city entry. To look across the state line, pan and zoom over the metro with no city filter, then choose **Browse in view**.

## How to look beyond the pins

Choose a community practice and open **Explore more directory leads**. Only country and practice carry over. Each name links to its directory search so you can inspect possible duplicates and the listed website. Where coverage is thin, open **Find groups in other directories**. The six starting points cover [cooperatives](https://ica.coop/en/directory/members), [community land trusts](https://www.cltweb.org/resources/clt-directory/), [food banks](https://www.foodbanking.org/global-reach/), [community energy](https://www.rescoop.eu/network), [repair cafés](https://www.repaircafe.org/en/visit/) and [Australian Landcare groups](https://landcareaustralia.org.au/find-a-group/). These are independent directories. Check their scope and reuse terms before using their data.

The [builder](../tools/build-practice-index.cjs) read 144,731 published directory records and found 698 additional names in 78 countries and territories. It checks for a website field, screens out common social links and signs of sensitive work, and skips normalized names already mapped or previously included in the same country. It saves only the name, country, US state where applicable and matched practice keys. A listed website may be stale. Alias names can slip through and separate branches with identical names can be missed. The [rules](../assets/js/map/practices.js) favor English names and organizations with public websites. They cannot establish impact, governance or service availability.

Rebuild after changing map records, directory shards or practice rules. The JavaScript tests compare the published index with a fresh build.

```sh
node tools/build-practice-index.cjs
node tools/build-practice-index.cjs --check
node --test tests/*.test.js assets/js/map/*.test.cjs
```

## From lead to candidate

1. Select an underrepresented place and a specific practice. Search in the local language. Follow a federation listing to the group's own site and look for recent activity.
2. Record a concrete example of who owns a resource, who votes, who can use it or who repairs it. Look for exclusion, fees, unpaid work and control by a sponsor. Leave unanswered questions open.
3. Check names, aliases, branches, locations and websites across exports and the current database. Distinguish an office address from service coverage. Withhold sensitive groups or places when discoverability is unclear.
4. Submit original summaries and dated field evidence under the [contribution rules](../data/CONTRIBUTING-DATA.md). A separate reviewer decides whether to accept a candidate. Publication and any location assignment are later decisions.

## First review batch

These 14 leads came from a separate review of public organization pages. The [pending proposals](../data/proposals/practice-discovery-2026-12-12.json) include field evidence and no coordinates. Public export name checks are preliminary. The canonical database was unavailable for identity checks. No organization here has been scored or endorsed.

### Kansas City area

| Source | Observable practice | Open review question |
| --- | --- | --- |
| [The Kansas City Food Hub](https://thekcfoodhub.com/contact-us/) | Farmers own and run a cooperative that distributes local food to retail and wholesale buyers. | Which farmers vote on prices and admission? |
| [816 Bicycle Collective](https://816bike.org/) | The Kansas City collective accepts donated bicycles and involves volunteers in helping people repair bikes. | Can participants become decision makers? |
| [PCs for People — Kansas City](https://www.pcsforpeople.org/locations/kansascity/) | The Kansas City branch combines electronics recycling with access to affordable computers, internet and digital skills training. | Check branch identity and current eligibility. |
| [Re.Use.Full](https://reusefull.org/) | Re.Use.Full connects donors of usable items with nonprofits and organizes reuse events in the Kansas City area. | Which items and recipients qualify today? |
| [Bridging The Gap](https://bridgingthegap.org/litter/) | Kansas City residents organizing neighborhood litter cleanups can borrow equipment from this environmental nonprofit. | Who sets priorities for cleanup sites? |
| [Cultivate KC](https://cultivatekc.lend-engine.com/) | Cultivate KC runs a tool library where members can reserve equipment for urban farms, gardens and neighborhood projects. | Check deposits and pickup arrangements before referring anyone. |
| [KC Digital Drive](https://www.kcdigitaldrive.org/) | KC Digital Drive convenes digital inclusion providers in the Kansas City region through the Digital Life Exchange. | Can residents set priorities alongside providers? |
| [Heartland Conservation Alliance](https://www.heartlandconservationalliance.org/conservation-program/) | This land trust works with other groups to protect and restore the Blue River watershed in the Kansas City region. | Who has long-term stewardship rights? |

### Other places

| Source | Observable practice | Open review question |
| --- | --- | --- |
| [Pingala Community Energy](https://www.pingala.org.au/) | Pingala works with community groups on shared solar and battery projects in Australia. | Who owns the equipment and receives savings? |
| [Som Energia](https://participa.somenergia.coop/processes/SomAG26?locale=es) | The energy cooperative held its 2026 general assembly with members taking part in Girona and online. | What decisions were binding on management? |
| [Equal Exchange](https://www.info.equalexchange.coop/articles/a-worker-owned-cooperative) | Equal Exchange describes a worker cooperative with an equal stake and vote for each worker-owner. | How do nonmember workers enter ownership? |
| [Riverford Organic Farmers](https://www.riverford.co.uk/ethics-and-ethos/employee-ownership) | Riverford describes its transition to full employee ownership through a trust for the people who work in the business. | Can employees replace trustees and direct surplus? |
| [Café Nayal](https://www.cafenayal.com/home_esp.html) | Café Nayal brings together seven coffee cooperatives representing small producers in Chiapas, Mexico. | How do growers set the terms of sale? |
| [Cooperlínia Ambiental do Brasil](https://cooperlinia.coop.br/) | This Brazilian cooperative brings recycling professionals together to manage waste and recover materials. | Which workers have a vote or share in proceeds? |

### Next review

Start with the Kansas City Food Hub. Check for an alias in the current database and look for producer voting rules and admission terms. Record unknowns if these are unavailable. For a quality check, have a second reviewer independently sample ten keyword matches per practice where possible. Report how many describe the practice, how many are false positives and how many remain uncertain.

```sh
python data/stage_organizations.py data/proposals/practice-discovery-2026-12-12.json --as-of 2026-12-12
```

The date above reproduces the initial structural check. Use the actual review date and refresh stale evidence for a new decision.
