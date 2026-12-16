"""Extract only the relevant tag from independently stored environment/comment records."""
import re

TOKEN=r'[0-9a-f]{48}'
def env_records(subject,level,env_lines):
    result=[]
    for line in env_lines:
        m=re.fullmatch(r'SUITE_CALL_TOKEN=('+TOKEN+r')',line)
        if m:result.append(dict(subject=subject,level=level,token=m[1]))
    return result

def comment_records(subject,comment):
    return [dict(subject=subject,level='allocation',token=t)
            for t in re.findall(r'(?:^|\s)ambit-tag=('+TOKEN+r')(?=\s|$)',comment)]

def strip_injected_comment(comment,issued):
    return ' '.join(word for word in comment.split(' ') if
                    not (word.startswith('ambit-tag=') and word[10:] in issued))
