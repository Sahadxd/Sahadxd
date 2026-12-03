"""Render real, API-visible GitHub statistics as self-contained noir SVGs."""
import json, os, urllib.request, datetime as dt, collections, html, pathlib, math
ROOT=pathlib.Path(__file__).resolve().parents[1]/'assets'/'live'
USER=os.getenv('GITHUB_USER','Sahadxd'); TOKEN=os.environ.get('GH_TOKEN','')
W=1060; BG='none'; WHITE='currentColor'; RED='#d32636'; GRAY='currentColor'
def txt(x,y,s,size=18,color=WHITE,anchor='start',bold=False):
    return f'<text x="{x}" y="{y}" font-family="Arial, sans-serif" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{700 if bold else 400}">{html.escape(str(s))}</text>'
def rect(x,y,w,h,fill='none',stroke='none',r=0):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}"/>'
def save(name,h,parts):
    ROOT.mkdir(parents=True,exist_ok=True)
    (ROOT/name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}">'+'<style>svg{color:#24292f}@media(prefers-color-scheme:dark){svg{color:#e6edf3}}</style>'+''.join(parts)+'</svg>',encoding='utf-8')
def gql(query,variables):
    request=urllib.request.Request('https://api.github.com/graphql',data=json.dumps({'query':query,'variables':variables}).encode(),headers={'Authorization':'Bearer '+TOKEN,'Content-Type':'application/json','User-Agent':'Sahadxd-noir-profile'})
    with urllib.request.urlopen(request,timeout=60) as response: result=json.load(response)
    if result.get('errors'): raise RuntimeError(result['errors'])
    return result['data']['user']
def streaks(days):
    ordered=sorted(days,key=lambda d:d['date']); longest=run=0; previous=None
    for d in ordered:
        date=dt.date.fromisoformat(d['date'])
        run=(run+1 if previous and date-previous==dt.timedelta(days=1) else 1) if d['contributionCount'] else 0
        longest=max(longest,run); previous=date
    bydate={dt.date.fromisoformat(d['date']):d['contributionCount'] for d in ordered}
    today=dt.datetime.now(dt.timezone.utc).date(); cursor=today if bydate.get(today,0) else today-dt.timedelta(days=1); current=0
    while bydate.get(cursor,0)>0: current+=1;cursor-=dt.timedelta(days=1)
    return current,longest
def render(calendar=None,repos=None,langs=None):
    days=[d for w in calendar['weeks'] for d in w['contributionDays']] if calendar else []
    current,longest=streaks(days) if calendar else ('—','—')
    values=[f"{calendar['totalContributions']:,}" if calendar else '—',repos if repos is not None else '—',current,longest]
    labels=['Contributions','Public repositories','Current streak','Longest streak']
    parts=[]
    for i,(v,label) in enumerate(zip(values,labels)):
        x=8+(i%2)*530; y=8+(i//2)*119
        parts.extend([rect(x,y,514,108,'none','#a32230',14),txt(x+20,y+51,v,42,RED,bold=True),txt(x+20,y+82,label,23)])
    parts.append(txt(8,285,'LANGUAGE DISTRIBUTION',23,bold=True))
    total=sum((langs or {}).values())
    top=sorted((langs or {}).items(),key=lambda x:(-x[1],x[0]))[:5]
    if total:
        other=total-sum(v for _,v in top)
        if other: top.append(('Other',other))
    cx,cy,r=148,410,92
    circumference=2*math.pi*r
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#858585" stroke-opacity=".24" stroke-width="33"/>')
    palette=['#b91c28','#df5260','#707780','#a7adb4','#82434b','#c6a0a4']
    offset=0
    for i,(name,size) in enumerate(top):
        pct=size/total; length=circumference*pct; color=palette[i]
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" stroke-width="33" stroke-dasharray="{length:.6f} {circumference-length:.6f}" stroke-dashoffset="{-offset:.6f}" transform="rotate(-90 {cx} {cy})"/>')
        offset+=length
        y=333+35*i
        parts.extend([rect(315,y-16,17,17,color,r=3),txt(346,y,name,21),txt(1030,y,f'{pct*100:.1f}%',21,anchor='end',bold=True)])
    parts.append(txt(cx,cy+7,'CODE',23,anchor='middle',bold=True))
    if not top: parts.append(txt(315,390,'No public language data' if calendar else 'Awaiting first workflow run',23))
    parts.append(txt(8,552,'Contributions and streaks: past year • Languages: owned and contributed public repos, by bytes',16,GRAY))
    parts.append(txt(1045,580,'Updated '+dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC') if calendar else 'Run the workflow to populate live data',16,GRAY,'end'))
    save('chronicles.svg',590,parts)

def main():
    if not TOKEN:
        raise RuntimeError('GH_TOKEN is required')

    # Retrieve contributions and public repository count
    data = gql(
        '''
        query($login: String!) {
            user(login: $login) {
                contributionsCollection {
                    contributionCalendar {
                        totalContributions
                        weeks {
                            contributionDays {
                                date
                                contributionCount
                            }
                        }
                    }
                }
                repositories(
                    privacy: PUBLIC,
                    ownerAffiliations: [OWNER]
                ) {
                    totalCount
                }
            }
        }
        ''',
        {'login': USER}
    )

    calendar = data['contributionsCollection']['contributionCalendar']
    repos = data['repositories']['totalCount']

    langs = collections.Counter()
    seen = set()

    # Process repository languages without duplicates
    def process_repository(repo):

        if repo['nameWithOwner'].lower() == f'{USER}/{USER}'.lower():
            return

        if repo['isPrivate'] or repo['isFork']:
            return

        if repo['id'] in seen:
            return

        seen.add(repo['id'])

        for edge in repo['languages']['edges']:
            language = edge['node']['name']
            langs[language] += edge['size']

        print('Included:', repo['nameWithOwner'])

    # Retrieve owned public repositories
    cursor = None

    while True:
        connection = gql(
            '''
            query($login: String!, $cursor: String) {
                user(login: $login) {
                    repositories(
                        first: 50,
                        after: $cursor,
                        privacy: PUBLIC,
                        ownerAffiliations: [OWNER],
                        isFork: false
                    ) {
                        pageInfo {
                            hasNextPage
                            endCursor
                        }
                        nodes {
                            id
                            nameWithOwner
                            isPrivate
                            isFork
                            languages(first: 100) {
                                edges {
                                    size
                                    node {
                                        name
                                    }
                                }
                            }
                        }
                    }
                }
            }
            ''',
            {'login': USER, 'cursor': cursor}
        )['repositories']

        for repo in connection['nodes']:
            process_repository(repo)

        if not connection['pageInfo']['hasNextPage']:
            break

        cursor = connection['pageInfo']['endCursor']

    # Retrieve repositories contributed to
    cursor = None

    while True:
        connection = gql(
            '''
            query($login: String!, $cursor: String) {
                user(login: $login) {
                    repositoriesContributedTo(
                        first: 50,
                        after: $cursor,
                        contributionTypes: [COMMIT, PULL_REQUEST],
                        includeUserRepositories: true
                    ) {
                        pageInfo {
                            hasNextPage
                            endCursor
                        }
                        nodes {
                            id
                            nameWithOwner
                            isPrivate
                            isFork
                            languages(first: 100) {
                                edges {
                                    size
                                    node {
                                        name
                                    }
                                }
                            }
                        }
                    }
                }
            }
            ''',
            {'login': USER, 'cursor': cursor}
        )['repositoriesContributedTo']

        for repo in connection['nodes']:
            process_repository(repo)

        if not connection['pageInfo']['hasNextPage']:
            break

        cursor = connection['pageInfo']['endCursor']

    # Display results in workflow logs
    print('Repositories included:', len(seen))
    print('Language distribution:', dict(langs))

    # Generate Editorial Noir statistics
    render(calendar, repos, langs)


if __name__ == '__main__':
    main()
