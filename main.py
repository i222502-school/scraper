import os
import tempfile
import json
import re
from github import Github
from git import Repo
from tqdm import tqdm

# CONFIG
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
MAX_REPOS_PER_TOPIC = 2000  
LANGUAGES = ["python"]
TOPICS = [
    "microservices", "mvc", "layered-architecture", "hexagonal-architecture",
    "clean-architecture", "onion-architecture", "event-driven",
    "domain-driven-design", "cqrs", "repository-pattern"
]
OUTPUT_JSONL = "training_data.jsonl"

# ARCHITECTURE DETECTION
def analyze_architecture(repo_path):
    """
    Multi-signal architecture detection:
    1. Folder structure
    2. File naming patterns
    3. Code patterns (imports, class names, decorators)
    """
    signals = {
        "3-layered": 0,
        "hexagonal": 0,
        "clean": 0,
        "onion": 0,
        "event-driven": 0,
        "mvc": 0,
        "repository-pattern": 0,
        "microservices": 0,
    }
    
    evidence = {k: [] for k in signals}
    all_files = []
    all_dirs = set()
    code_content = []
    
    # collect all files and directories
    for dirpath, dirnames, filenames in os.walk(repo_path):
        rel_dir = os.path.relpath(dirpath, repo_path).lower()
        all_dirs.add(rel_dir)
        for d in dirnames:
            all_dirs.add(d.lower())
        for fn in filenames:
            all_files.append(fn.lower())
            if fn.endswith(('.py', '.java')):
                try:    
                    with open(os.path.join(dirpath, fn), 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()
                        code_content.append((fn, content[:5000]))
                except:
                    pass
    
    all_dirs_str = ' '.join(all_dirs)
    all_files_str = ' '.join(all_files)
    all_code = '\n'.join([c[1] for c in code_content])
    
    # --- FOLDER STRUCTURE SIGNALS ---
    
    # 3 layered
    if any(x in all_dirs_str for x in ['controller', 'service', 'repository', 'dao']):
        signals["3-layered"] += 3
        evidence["3-layered"].append("Found controller/service/repository folders")
    if any(x in all_dirs_str for x in ['presentation', 'business', 'data']):
        signals["3-layered"] += 2
        evidence["3-layered"].append("Found presentation/business/data layers")
    
    # hexagonal
    if any(x in all_dirs_str for x in ['adapter', 'port', 'domain']):
        signals["hexagonal"] += 3
        evidence["hexagonal"].append("Found adapters/ports/domain folders")
    if 'infrastructure' in all_dirs_str and 'domain' in all_dirs_str:
        signals["hexagonal"] += 2
        evidence["hexagonal"].append("Found infrastructure + domain separation")
    
    # clean architecture
    if any(x in all_dirs_str for x in ['usecase', 'use_case', 'usecases']):
        signals["clean"] += 3
        evidence["clean"].append("Found usecases folder")
    if 'entities' in all_dirs_str and 'interface' in all_dirs_str:
        signals["clean"] += 2
        evidence["clean"].append("Found entities + interfaces")
    
    # onion
    if 'core' in all_dirs_str and 'infrastructure' in all_dirs_str:
        signals["onion"] += 2
        evidence["onion"].append("Found core + infrastructure")
    if 'application' in all_dirs_str and 'domain' in all_dirs_str:
        signals["onion"] += 2
        evidence["onion"].append("Found application + domain layers")
    
    # event-driven
    if any(x in all_dirs_str for x in ['event', 'handler', 'listener', 'subscriber', 'publisher']):
        signals["event-driven"] += 2
        evidence["event-driven"].append("Found event-related folders")
    
    # mvc
    if all(x in all_dirs_str for x in ['model', 'view', 'controller']):
        signals["mvc"] += 4
        evidence["mvc"].append("Found model/view/controller folders")
    
    # --- CODE PATTERN SIGNALS ---
    
    # respository pattern
    repo_pattern = re.findall(r'class\s+\w*Repository', all_code, re.IGNORECASE)
    if repo_pattern:
        signals["repository-pattern"] += len(repo_pattern)
        evidence["repository-pattern"].append(f"Found {len(repo_pattern)} Repository classes")
    
    # service layer
    service_pattern = re.findall(r'class\s+\w*Service', all_code, re.IGNORECASE)
    if service_pattern:
        signals["3-layered"] += min(len(service_pattern), 3)
        evidence["3-layered"].append(f"Found {len(service_pattern)} Service classes")
    
    # controller pattern
    controller_pattern = re.findall(r'class\s+\w*Controller|@Controller|@RestController|@RequestMapping', all_code)
    if controller_pattern:
        signals["3-layered"] += min(len(controller_pattern), 3)
        signals["mvc"] += min(len(controller_pattern), 2)
        evidence["3-layered"].append(f"Found {len(controller_pattern)} Controller patterns")
    
    # event patterns
    event_patterns = re.findall(r'@EventListener|EventHandler|on_event|publish|subscribe|emit', all_code, re.IGNORECASE)
    if event_patterns:
        signals["event-driven"] += min(len(event_patterns), 4)
        evidence["event-driven"].append(f"Found {len(event_patterns)} event patterns")
    
    # use case patterns
    usecase_patterns = re.findall(r'class\s+\w*UseCase|class\s+\w*Interactor|execute\s*\(', all_code)
    if usecase_patterns:
        signals["clean"] += min(len(usecase_patterns), 3)
        evidence["clean"].append(f"Found {len(usecase_patterns)} UseCase patterns")
    
    # Port/Adapter patterns
    port_patterns = re.findall(r'class\s+\w*Port|class\s+\w*Adapter|Interface\s+\w*Port', all_code, re.IGNORECASE)
    if port_patterns:
        signals["hexagonal"] += min(len(port_patterns), 3)
        evidence["hexagonal"].append(f"Found {len(port_patterns)} Port/Adapter patterns")
    
    # dependency injection (indicates layered architecture)
    di_patterns = re.findall(r'@Inject|@Autowired|def __init__\(self,\s*\w+:', all_code)
    if len(di_patterns) > 3:
        signals["3-layered"] += 1
        evidence["3-layered"].append("Found dependency injection patterns")
    
    # filter to architectures with evidence
    detected = {k: v for k, v in signals.items() if v >= 2}
    
    # primary architecture (highest signal)
    if detected:
        primary = max(detected, key=detected.get)
    else:
        primary = "unknown"
    
    return {
        "signals": signals,
        "detected": detected,
        "evidence": {k: v for k, v in evidence.items() if v},
        "primary": primary,
        "confidence": signals.get(primary, 0) if primary != "unknown" else 0
    }

# EXTRACT MEANINGFUL CODE SNIPPETS
def extract_code_smart(repo_path, max_chars=15000):
    """Extract most relevant code files (controllers, services, etc.)"""
    priority_patterns = [
        r'controller', r'service', r'repository', r'usecase', r'handler',
        r'adapter', r'port', r'domain', r'entity', r'model', r'event'
    ]
    
    files_with_priority = []
    
    for dirpath, _, filenames in os.walk(repo_path):
        for fn in filenames:
            if not fn.endswith(('.py', '.java')):
                continue
            filepath = os.path.join(dirpath, fn)
            rel_path = os.path.relpath(filepath, repo_path).lower()
            
            # Calculate priority
            priority = 0
            for pattern in priority_patterns:
                if pattern in rel_path:
                    priority += 1
            
            # Skip test files
            if 'test' in rel_path:
                priority -= 5
            
            try:
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    if len(content) > 100:  # Skip tiny files
                        files_with_priority.append((priority, rel_path, content))
            except:
                pass
    
    # sort by priority (descending) and take best files
    files_with_priority.sort(key=lambda x: -x[0])
    
    result = []
    total_chars = 0
    for priority, path, content in files_with_priority:
        if total_chars + len(content) > max_chars:
            remaining = max_chars - total_chars
            if remaining > 500:
                result.append(f"# File: {path}\n{content[:remaining]}\n...")
            break
        result.append(f"# File: {path}\n{content}")
        total_chars += len(content)
    
    return "\n\n".join(result)

# CREATE BETTER TRAINING DATA
def create_training_data(cloned_repos, output_file=OUTPUT_JSONL):
    """Create high-quality training examples."""
    examples = []
    
    for full_name, path in tqdm(cloned_repos, desc="Processing repos"):
        analysis = analyze_architecture(path)
        
        # skip repos with no detected architecture (low quality)
        if analysis["primary"] == "unknown" or analysis["confidence"] < 2:
            print(f"  Skipping {full_name} - no clear architecture detected")
            continue
        
        code_text = extract_code_smart(path)
        if len(code_text) < 500:
            print(f"  Skipping {full_name} - insufficient code")
            continue
        
        # create detailed target output
        target = f"""ARCHITECTURE ANALYSIS REPORT:

Primary Architecture: {analysis['primary']}
Confidence Score: {analysis['confidence']}/10

Detected Patterns:
{chr(10).join(f'- {k}: {v} signals' for k, v in analysis['detected'].items())}

Evidence Found:
{chr(10).join(f'- [{k}] {", ".join(v)}' for k, v in analysis['evidence'].items())}

Compliance Status: {'COMPLIANT' if analysis['confidence'] >= 3 else 'NEEDS REVIEW'}"""

        example = {
            "input": f"RULES: Analyze the following code for architecture compliance. Identify architectural patterns, layers, and any violations.\n\nCODE:\n{code_text}",
            "target": target,
            "metadata": {
                "repo": full_name,
                "primary_arch": analysis["primary"],
                "confidence": analysis["confidence"]
            }
        }
        examples.append(example)
    
    # save to JSONL
    with open(output_file, "w") as f:
        for ex in examples:
            # Don't include metadata in training
            f.write(json.dumps({"input": ex["input"], "target": ex["target"]}) + "\n")
    
    print(f"\n[+] Created {len(examples)} training examples")
    print(f"[+] Saved to {output_file}")
    
    # Print distribution
    from collections import Counter
    arch_dist = Counter(ex["metadata"]["primary_arch"] for ex in examples)
    print(f"\nArchitecture distribution:")
    for arch, count in arch_dist.most_common():
        print(f"  {arch}: {count}")
    
    return examples

# SEARCH & CLONE
def search_and_clone(topics, max_repos_per_topic=50, languages=None):
    """Search GitHub by topics and clone repos."""
    if not GITHUB_TOKEN or GITHUB_TOKEN == "your_token_here":
        raise RuntimeError("Set GITHUB_TOKEN environment variable")

    g = Github(GITHUB_TOKEN)
    cloned_repos = []

    for topic in topics:
        for lang in (languages or ["python"]):
            query = f"topic:{topic} language:{lang} stars:>50"
            print(f"[+] Searching topic '{topic}' language '{lang}'")
            
            try:
                results = g.search_repositories(query, sort="stars", order="desc")
                
                count = 0
                for repo in results:
                    if count >= max_repos_per_topic:
                        break
                    
                    # Skip forks and archived repos
                    if repo.fork or repo.archived:
                        continue
                        
                    print(f"{count}  Cloning {repo.full_name} ({repo.stargazers_count} stars)")

                    tmpdir = tempfile.mkdtemp(prefix="archcomp_")
                    dest = os.path.join(tmpdir, repo.name)
                    try:
                        Repo.clone_from(repo.clone_url, dest, depth=1)  # shallow clone
                        cloned_repos.append((repo.full_name, dest))
                        count += 1
                    except Exception as e:
                        print(f"  [-] Failed to clone {repo.full_name}: {e}")
            except Exception as e:
                print(f"[-] Search failed for {topic}/{lang}: {e}")
                
    print(f"\n[+] Total cloned repos: {len(cloned_repos)}")
    return cloned_repos

# MAIN
if __name__ == "__main__":
    # clone repos
    cloned = search_and_clone(TOPICS, max_repos_per_topic=MAX_REPOS_PER_TOPIC, languages=LANGUAGES)
    
    data = create_training_data(cloned)
    
    print(f"[+] Total training examples: {len(data)}")