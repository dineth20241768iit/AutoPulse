DEV notes
---
## general suggestions
I suggest using the same virtual python environment. I have not included my python venv (large size). run the requrements.txt file as note that I have used *Python 3.15.2*. make sure to use the same version so we are in the same page.

## UV
the project has been changed to use UV as the python dependencies and venv manager leanding to complicaitons iwth venv (pip) and resolving evolving dependencies. therefore, inorder to be uptodate with the packages and you editor to register the .venv, install the UV using

```powershell
winget install uv
```
To build the local venv using UV, pass the
```powerhsell
uv sync
```
if you want to install a package, DO NOT use pip at all! use the 
```powershell
uv add <dependecny-name>
```
command to add dependencies. uv will automatically update the uv.lock file and te pyproject.toml files. pyproject.toml ad uv.lock are responsible for tracking the dependencies.

If there are files that you wish not to add to the git tracking list, include it in the .gitignore file.
## Remote repository maintenance
Branches are for significant forks fo work in the project. we don't have to fork (branch out) for every internal feature of the project. for instance, branching out for "frontend" and "backend" is the incorrect structure, and branching out for changes in the development direction is the correct structure.Read [this](https://git-scm.com/book/en/v2/Git-Branching-Branches-in-a-Nutshell) for more reference. there is a branch called dev. push your code into that from now on using the
```powershell
git push origin dev
```
 command. that will push your code to the volatile branch and keep the main branch as the production downstream (thus stable) branch.
## README.md
I will maintain the readme file. do not add anything to the main project readme. instead explain your work or leave any other notes in 'notebooks' folder as a md file.
