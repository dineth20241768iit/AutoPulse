# Used car prices prediction under shock variables

### Introduction
This work explores the impact to prediction models from macroeconomic and policy change shock variables. we aim to explore the performance of existing models and implement a model that takes said variables into account and make adjust to such shock variables.
### Process
#### Indexing available data
We searched for data sets and read the existing research. which does not include a clear dataset that satisfies our data requirements. we require a data of vehicles sold between the year 2019-present date. For that we have decided to parse web page archiving site [waybackMachine](web.archive.org).
For that we interfaced with [CDX](https://www.google.com/url?sa=t&source=web&rct=j&opi=89978449&url=https://archive.org/help/wayback_api.php&ved=2ahUKEwiw3O6e89qXAxXOyTgGHUkRHvAQFnoECA8QAQ&usg=AOvVaw2Q8XdAQddzJrOPO0XwOrTa); the API used to browse the collected data. After collecting a comprehensive account of the available snapshots, we look for repeated scans, other anomalies and clean the list of archive.

#### Extracting indexed archives
To Extract data from the archives in wayback machine, the archives are downloaded and extracted and the HTML or JS code is parsed. for this we deciede that its muhc more convenient to use an agent that can parse the archievs rather than a web scraping script or a bot. reason beng that we are going thrug sites that span across 7 years and their structure has changed over the years. and we expect to run into issues using a scrpit.

### AI agents
we will be using claude 