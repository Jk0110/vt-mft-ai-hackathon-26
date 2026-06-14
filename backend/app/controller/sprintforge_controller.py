from app.mcp.azure_devops import list_projects, list_project_teams, list_iterations

async def fetch_project_info_from_azure_devops():
    projects_dict = {}
    projects = await list_projects()
    for proj in projects:
        p = proj.get("name")
        # print("Project:", p)

        teams = await list_project_teams(p)
        # Handle teams - could be a dict with teams key or a list
        teams_list = teams if isinstance(teams, list) else teams.get("name")
        projects_dict[p] = teams_list
        # print(f"Teams in project {p}: {teams_list}")
        print("✅Fetched project and team info from Azure DevOps\n")
    
    return projects_dict

async def fetch_iterations(project: str, team: str):
    iterations = await list_iterations(project, team)
    iter_dict = {}
    for iter in iterations:
        iter_name = iter.get("name")
        iter_id = iter.get("id")
        iter_dict[iter_name] = iter_id
        # print(f"Iteration: {iter_name}, ID: {iter_id}")
        print("✅Fetched iterations from Azure DevOps\n")
    return iter_dict