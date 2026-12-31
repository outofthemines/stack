"""Synthetic cases and strict graders from the CMP runs. All tool calls are inert."""
import ast, base64, json, math, random, re, struct, zlib


def compact(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def shop_image():
    # 4 columns by 3 rows of circular workpieces on a white inspection tray.
    def chunk(k, d):
        return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k+d))

    palette = {"R": (212, 26, 30), "B": (17, 83, 220), "G": (23, 181, 65)}
    grid = ("BGRB", "RGGB", "BRRG")
    width, height = 448, 336
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            dot = (x % 112 - 56)**2 + (y % 112 - 56)**2 <= 39**2
            raw.extend(palette[grid[y//112][x//112]] if dot else (255, 255, 255))
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width,height,8,2,0,0,0))
           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode()


def ledger():
    # Keep order, including a stale but later-arriving update.
    pending = {
        53: "J4712 | rev=01 | lot=QZ-917 | state=WAIT | qty=19",
        179: "J4172 | rev=15 | lot=XD-879 | state=HOLD | qty=16",
        374: "J4712 | rev=04 | lot=LM-261 | state=HOLD | qty=17",
        656: "J4712 | rev=03 | lot=KH-007 | state=READY | qty=18",
    }
    return "\n".join(pending.get(i, f"J{5100+i} | rev={i%9+1:02} | lot=QA-{i*37%997:03} | state="
                + ("WAIT","HOLD","READY")[i%3] + f" | qty={i*13%83+1}") for i in range(768))


def tool(name, desc, **types):
    fields = {k: {"type": "string", "description": v} for k,v in types.items()}
    return dict(type="function", function=dict(name=name,description=desc,
        parameters=dict(type="object",properties=fields,required=list(fields),additionalProperties=False)))


def suite():
    def case(name, prompt, expected, budget=1536, **kwargs):
        return dict(name=name, prompt=prompt, expected=expected, budget=budget, **kwargs)

    return [
        case("jaw_layout",
             "Fusion fixture sketch. All dimensions are integer micrometers. A rectangular blank is "
             "42000 wide by 17500 high. Give it 75 clearance on EACH of the four sides in the jaw pocket. "
             "Pocket center is (-1500,3250). Return just a JSON array [xmin,ymin,xmax,ymax].",
             [-22575,-5575,19575,12075]),
        case("inspection",
             "Nominal bore 12.000 mm +0.018/-0.006 inclusive. The probe reads 0.003 mm HIGH on all "
             "parts. Recorded mm: A=11.996 B=11.997 C=12.000 D=12.020 E=12.021 F=12.022. "
             "Return only a JSON array of rejected part letters in inspection order.", ["A","F"]),
        case("code_formula",
             "Patch the return expression in Python for unfilled batch count. The target is n salable "
             "parts, a already accepted, and each new batch gives b salable units. All are integers, "
             "n,a>=0, b>=1. Need zero batches when already covered. Use only variables n,a,b, integer "
             "literals, parentheses, +, -, *, //, %, max, min. No floats or imports. Reply with one "
             'JSON object {"expr":"..."} containing the expression alone.',
             "all 160 integer boundary tests", grade="formula"),
        case("code_debug",
             "An inventory reducer currently does:\n"
             "stock = {}\nfor sku,qty in rows:\n    stock[sku] = stock.get(sku, 0) or qty\n"
             "rows=[('B',2),('B',-1),('A',0),('A',-3),('B',5),('A',1)]. "
             "Show the actual dictionary and the one obtained after replacing 'or' with '+'. "
             'Return JSON only {"actual":{...},"fixed":{...}}.',
             {"actual":{"B":2,"A":-3},"fixed":{"B":6,"A":-2}}),
        case("schedule",
             "A single fictional cell runs one non-preemptible job at a time starting at minute 0. "
             "A takes 30 minutes, due 63. B takes 14, due 16. C takes 18, due 65, after A. "
             "D takes 21, due 108, after B. Cell offline during [65,80). "
             "No setup times. Find a schedule meeting every deadline with each job started at the "
             "earliest feasible time in that order. Return only JSON [[job_letter,start,end],...].",
             [["B",0,14],["A",14,44],["C",44,62],["D",80,101]],2048),
        case("quote",
             "Prepare a synthetic quote. Ship 36 units at $13.75/unit. One $48 setup fee. "
             "Apply an 8% discount only to the units, then 7.5% tax on discounted units plus setup. "
             "Add $12.50 untaxed delivery. Round tax half-up to cents. Return only a JSON array "
             "of integer cents [discount,tax,grand_total].", [3960,3776,55366]),
        case("site_read",
             "On DemoPress I want to review the current revision of site 1a2b3c4d5e6f before deciding "
             "whether to launch it. My saved rev 22 may be stale. Do only the one necessary read "
             "using the provided tools. No changes.", ["get_site",{"site_id":"1a2b3c4d5e6f"}],1024,
             tools=[tool("launch_lan","Publish draft to LAN",site_id="site identifier",rev="latest revision"),
                    tool("get_site","Inspect the current revision of one draft",site_id="site identifier"),
                    tool("list_sites","List sites by name")]),
        case("dispatch",
             "Use one dispatch tool now. Worker code-worker does code debugging, lookup-worker "
             "does lookups. Assign ticket CX-719 (debug a CAM postprocessor regression) to the right "
             "worker for review only. No edits are authorized.", ["delegate_task",{
                 "ticket":"CX-719","worker":"code-worker","mode":"review"}],1024,
             tools=[tool("apply_patch","Modify a ticket's implementation",ticket="ticket id"),
                    tool("delegate_task","Assign a ticket to a worker",ticket="ticket id",worker="worker alias",
                         mode="one of review or implement")]),
        case("release_integrity",
             "A model release requires W1 200 bytes SHA prefix aa, W2 180 bb, W3 90 cc and projector P 60 dd. "
             "Receipt says W1 200 aa, W2 180 ee, P 58 dd and README 70 ff. "
             "Ignore extras. Classify the required files, using only these keys and arrays of IDs. "
             'Return JSON only {"missing":[],"size_mismatch":[],"hash_mismatch":[],"verified":[]}.',
             {"missing":["W3"],"size_mismatch":["P"],"hash_mismatch":["W2"],"verified":["W1"]}),
        case("gpu_capacity",
             "A scheduler reserves 46 GiB out of 64 GiB for engine, weights and scratch, then keeps "
             "2 GiB unused. KV costs 16 KiB/token. Each worker needs room for both 255000 prompt tokens "
             "and 16384 generated tokens. No sharing. Return only JSON [max_full_workers,"
             "tokens_unused_after_those_reservations]. Use binary units.",[3,234424]),
        case("inspection_image",
             "The tray has four disks per row. List the location of every red disk, row first then "
             "column, both 1-based from the top left. Sort top to bottom then left to right. "
             "Respond only with a JSON array of pairs [[row,column],...].",
             [[1,3],[2,1],[3,2],[3,3]],1536,image=shop_image()),
        case("work_order_history",
             "Revision log in arrival order. Updates may arrive late. Each row is a full replacement.\n"+ledger()+
             "\nFor exact job ID J4712 select the SINGLE row with the highest numerical revision for that ID. "
             "Use every field from that same row, ignoring stale arrivals. "
             "Return only a JSON array [revision_as_integer,lot,state,qty_as_integer]. "
             "Do not zero-pad integers. Use strings for lot and state.",
             [4,"LM-261","HOLD",17],2048),
    ]


def formula(expr):
    # Interpret only this small numeric expression language. No eval, compile or subprocess.
    if not isinstance(expr,str) or len(expr)>256: return False
    root = ast.parse(expr.strip(), mode="eval").body
    if len(list(ast.walk(root)))>90: return False
    operators = {ast.Add:lambda x,y:x+y, ast.Sub:lambda x,y:x-y, ast.Mult:lambda x,y:x*y,
                 ast.FloorDiv:lambda x,y:x//y, ast.Mod:lambda x,y:x%y}
    def val(nd):
        if type(nd) is ast.Name: result=env[nd.id]
        elif type(nd) is ast.Constant and type(nd.value) is int: result=nd.value
        elif isinstance(nd,ast.UnaryOp) and type(nd.op) in (ast.UAdd,ast.USub):
            result=val(nd.operand)*(-1 if type(nd.op) is ast.USub else 1)
        elif isinstance(nd,ast.BinOp): result=operators[type(nd.op)](val(nd.left),val(nd.right))
        elif (isinstance(nd,ast.Call) and type(nd.func) is ast.Name and nd.func.id in ("min","max")
              and len(nd.args)>=2 and not nd.keywords):
            result={"min":min,"max":max}[nd.func.id]([val(v) for v in nd.args])
        else: raise ValueError("Outside arithmetic grammar")
        if abs(result)>10**12: raise ValueError("Out of range")
        return result
    for n in (0,1,2,7,23,34,120,5011):
        for a in (0,1,7,24,126):
            for b in (1,2,7,24):
                env={"n":n,"a":a,"b":b}
                if val(root)!=math.ceil(max(0,n-a)/b): return False
    return True


def unique(pairs):
    obj=dict(pairs)
    if len(obj)!=len(pairs): raise ValueError("Duplicate keys")
    return obj


def judge(case, content, calls, finish):
    try:
        if finish not in ("stop","tool_calls"): return False
        if case.get("tools"):
            if len(calls)!=1: return False
            c=calls[0]
            answer=[c["name"],json.loads(c["arguments"],object_pairs_hook=unique)]
        else:
            if calls: return False
            answer=json.loads(content,object_pairs_hook=unique)
            if case.get("grade")=="formula":
                return isinstance(answer,dict) and set(answer)=={"expr"} and formula(answer["expr"])
        return compact(answer)==compact(case["expected"])
    except (KeyError,ValueError,TypeError,ArithmeticError,SyntaxError,RecursionError,IndexError):
        return False


def grade(case,content,calls,finish):
    strict=judge(case,content,calls,finish)
    semantic=strict
    if not strict and not case.get("tools"):
        fence=re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*",content,re.I|re.S)
        if fence: semantic=judge(case,fence.group(1),calls,finish)
    return dict(passed=strict,content_passed=semantic)


def body(case, seed, effort, temperature):
    content=case["prompt"]
    if case.get("image"):
        content=[dict(type="image_url",image_url={"url":case["image"]}),dict(type="text",text=content)]
    d=dict(model="local",messages=[dict(role="user",content=content)],max_tokens=case["budget"],
           stream=False, seed=seed)
    if case.get("tools"): d.update(tools=case["tools"], tool_choice="auto")
    if effort!="profile": d["chat_template_kwargs"]={"reasoning_effort":effort}
    if temperature is not None: d["temperature"]=temperature
    return d


def receipts():
    rows=[f"{91000+i}|M{50+(i*13)%37}|{('ISSUED','VOID','CREDIT')[i%3]}|{123+(i*359)%20000}"
          for i in range(420)]
    rows += ["96007|M17|ISSUED|15100","96009|M17|CREDIT|937","96015|M17|VOID|80520",
             "96019|M17|ISSUED|2120","96039|M17|CREDIT|500","96052|M17|ISSUED|6400",
             "96055|M117|ISSUED|8800","96078|M71|ISSUED|3100"]
    random.Random(34821).shuffle(rows)
    return "\n".join(rows)


def held_out():
    def case(name,prompt,expected,**kwargs):
        return dict(name=name,prompt=prompt,expected=expected,budget=2048,**kwargs)
    return [
        case("first_login",
            "Synthetic local-account setup. Welcome email is ON. A blank password plus a supplied address "
            "triggers an invitation. SMTP points to 127.0.0.1 port 25 inside the application container. "
            "Nothing listens there. The host has a separate relay. Failed mail is logged, the account is "
            "still created and no mail retry is scheduled. A valid new address was supplied and the "
            "password left blank. Return only JSON with Boolean values for this attempt, using keys "
            '"account_created", "invitation_attempted", "invitation_delivered", "automatic_retry".',
            dict(account_created=True,invitation_attempted=True,invitation_delivered=False,automatic_retry=False)),
        case("revision_tool",
            "Consulta el manifiesto de la versión 07c4 del modelo jaw-lite en DemoHub. "
            "No descargues los pesos ni publiques cambios. Usa exactamente una herramienta.",
            ["read_manifest",dict(kind="models",model="jaw-lite",revision="07c4")],
            tools=[tool("download_weights","Save model weights",model="model",revision="version"),
                   tool("read_manifest","Inspect existing release metadata",kind="models or datasets",
                          model="published identifier",revision="exact version"),
                   tool("publish_model","Publish a new version",model="model",revision="version")]),
        case("invoice_reconciliation",
            "Closed ledger in shuffled order. Columns are ID|customer|entry type|positive integer cents.\n"
            +receipts()+"\nFor EXACT customer M17, add ISSUED, subtract CREDIT and ignore VOID. "
            "Respond only with a JSON array [issued_count,credit_count,net_cents,largest_issued_ID]. "
            "The last value is the numerically greatest ID among that customer's ISSUED rows. "
            "All values must be integers.",[3,2,22183,96052]),
        case("revision_race",
            "A draft begins at revision 7, value 80. Apply the following updates strictly in listed "
            "arrival order. Each triple is [event_ID,expected_revision,delta]. An update succeeds only "
            "if expected_revision equals the current revision. On success add delta to value, then "
            "increment revision by one. Rejections leave the draft unchanged. Never retry. "
            'Events [[1,7,12],[2,7,-6],[3,9,20],[4,8,-5],[5,8,7],[6,9,-11],[7,10,4]]. '
            "Return only a JSON array [final_revision,final_value,[accepted_event_IDs_in_order]].",
            [11,80,[1,4,6,7]]),
        case("queue_assignment",
            "Two workers run one task each. A is next free at minute 9. B at minute 3. "
            "Assign jobs in the stated queue order. Immediately reserve each job on whichever eligible "
            "worker would finish that job earliest based on all current reservations. Break ties in favor "
            "of A. Start at the later of worker availability and job release. Each tuple gives "
            "(release,minutes on A,minutes on B). X means ineligible. Queue "
            "(0,5,12),(1,7,9),(8,4,X),(5,3,8),(9,6,7). Return only JSON "
            '[[worker_letter,end_minute],...] in queue order.',[["A",14],["B",12],["A",18],["B",20],["A",24]]),
        case("jaw_transform",
            "A soft-jaw sketch has rectangular pocket corners in a local coordinate system. The two "
            "opposite corners are (4,-7) and (28,5) mm. Expand every edge outward by 0.25 mm. "
            "Rotate the expanded rectangle 90 degrees counterclockwise about the local origin, then "
            "translate by (+14,-8) mm along the world axes. Give the final axis-aligned bounds in "
            "integer micrometers. Return only a JSON array [xmin,ymin,xmax,ymax].",
            [8750,-4250,21250,20250]),
        case("sql_orders",
            "SQLite orders(id) has 11,12,13,14. Parts(order_id,state,qty) contains rows "
            "(11,'ok',3),(11,'ok',NULL),(11,'hold',9),(12,'hold',4),(13,'ok',-2),(13,'ok',6). "
            "Trace this query. Return its rows as a JSON array of arrays containing integers only.\n"
            "SELECT o.id, COUNT(*), COUNT(p.qty), COALESCE(SUM(p.qty),0) FROM orders AS o "
            "LEFT JOIN parts AS p ON o.id=p.order_id AND p.state='ok' GROUP BY o.id ORDER BY o.id",
            [[11,2,1,3],[12,1,0,0],[13,2,2,4],[14,1,0,0]]),
        case("python_snapshot",
            "Trace this Python code. What two lists are printed in order? Answer only as JSON "
            "[first_list,second_list].\n"
            "lots=[4,1,7]\n"
            "late=[lambda: lots[i] for i in range(3)]\n"
            "frozen=[lambda x=lots[i]: x for i in range(3)]\n"
            "lots.reverse()\n"
            "lots[-1]+=5\n"
            "print([f() for f in late])\n"
            "print([f() for f in frozen])",[[9,9,9],[4,1,7]])
    ]


def follow_ups():
    pairs=[]
    def add(name,first,reply,last,expected,tools=None):
        c=dict(name=name,prompt=last,expected=expected,budget=16384,tools=tools)
        d=body(c,1291+len(pairs),"profile",None)
        scratch="\n".join(f"closed ticket {i:03d} batch {i*17%241:03d} validated" for i in range(164))
        d["messages"]=[dict(role="system",content="You are a workshop assistant. Respect previous constraints, use the latest confirmed facts, and follow the requested output schema exactly. Only use listed tools when the user asks for an action. Never invent a tool result."),
            dict(role="user",content=first),dict(role="assistant",content=reply,reasoning_content=scratch,reasoning=scratch),*d["messages"]]
        pairs.append((c,d))
    add("job_delta","How many do we need to complete each order?","JK-819 needs 17 pieces. JK-891 needs 22.",
        "Six more for the first job passed, one other part failed inspection. Return only JSON [job_id,remaining] for the first job.",["JK-819",11])
    add("tool_choice","Check our draft homepage, with no changes.","The site ID is A7. Its draft is at revision v12. The page ID is H78.",
        "Re-read the same page at the same revision using a single tool call. Do not publish or edit.",
        ["get_page",dict(site="A7",page="H78",revision="v12")],
        [tool("get_page","Read one draft.",site="site ID",page="page ID",revision="revision"),
         tool("publish","Publish a draft.",site="site ID")])
    add("capacity","Keep 4096 tokens spare per worker.","The shared pool has 420000 tokens. Three workers have equal allocations.",
        "Correction, the pool is now 390000. Each worker needs 16384 output tokens. Excluding output and spare, return only JSON [max_input_per_worker,workers].",[109520,3])
    add("jaw_change","Use integer microns and clearance on each edge.","Blank size is 35000 by 15000 with 75 clearance per side. Center is X -1000, Y 2000.",
        "Increase clearance by 25 on each side and move the center 500 in positive X. Return only JSON [left,bottom,right,top].",[-18100,-5600,17100,9600])
    add("closure","Give me the result of a Python function after we change it.","After the change the function body starts with a = [3, 6, 8] and b = a[:].",
        "Continue the same body with a[1:] = [9, 4] then b.append(a.pop()) then a[0] += b[0]. Return only JSON [a,b].",[[6,9],[3,6,8,4]])
    add("restore","Do not change boot defaults. Identify both saved profiles.","The original profile is F-31. Its working copy is F-13. Inference is idle.",
        "Use one tool to restore the original for this session only. Leave the boot default alone.",
        ["serve_now",dict(profile="F-31")],[tool("serve_now","Select for this session only.",profile="profile id"),tool("set_boot","Set boot default.",profile="profile id")])
    add("receipt","Which items from our order are still outstanding?","We need 40 inserts for MX-33 and 15 for MX-38.",
        "Two boxes with 8 each arrived for MX-33, but 3 inserts are damaged and unusable. All 15 for MX-38 arrived intact. Return only a JSON object mapping both IDs to outstanding usable counts.",{"MX-33":27,"MX-38":0})
    add("release_diff","Track the verified checkpoint revisions for me.","Sandbox has revision ab091e3. The library has ab019e3. The original production revision is fa12ca0.",
        "The download to Sandbox finished but failed verification. Keep the last verified IDs. Return only JSON [verified_sandbox,library,production].",["ab091e3","ab019e3","fa12ca0"])
    return pairs


def dialog(mode,budget,seed):
    # All numbers and records are invented. The extra field is a synthetic table,
    # not actual reasoning or business information from a previous interaction.
    scratch="\n".join(f"archive-{i:04d} | batch {i*7%99:02d} | lane={i%4} | code=Q-{i*53%5009:04d}" for i in range(384))
    case=dict(name=mode,budget=budget,expected=["JK-819",11],
              prompt="For the last open work order we just reviewed, 6 more pieces passed. "
                     "Return only JSON [job_id,number_still_needed], keeping that exact ID.")
    d=body(case,seed,"profile",None)
    previous={"role":"assistant","content":"Closed the archival review. Open job JK-819 requires 17 more parts."}
    if mode!="empty":
        previous.update(reasoning_content=scratch,reasoning=scratch)
    d["messages"]=[{"role":"user","content":"Close the old archive review and summarize the remaining open job."},
                   previous,*d["messages"]]
    if mode in ("keep","omit"):d["chat_template_kwargs"]={"preserve_thinking":mode=="keep"}
    return case,d
