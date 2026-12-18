#!/usr/bin/env python3
"""Build the shortcut that `wa.py send` depends on.

Writes a signed .shortcut into OUT_DIR (argv[1]) and prints its path. Then run
`open <path>`; the user must click "Add Shortcut" to import it. The name defaults to
"WhatsApp Send (zap)"; set $ZAP_SHORTCUT to the same value for both scripts to change it.

Shape: input JSON {"phone": "+<digits>", "text": "..."} -> Get Dictionary ->
phone/text values -> Phone Number action (coerces the recipient; a raw text
recipient fails with "erro desconhecido") -> Send Message with WhatsApp as the
app (INSendMessageIntent), ShowWhenRun off (a confirmation sheet fails under
`shortcuts run`).
"""
import os, plistlib, subprocess, sys, uuid

NAME = os.environ.get("ZAP_SHORTCUT", "WhatsApp Send (zap)")
U = lambda: str(uuid.uuid4()).upper()


def var(u, name):
    return {"Value": {"OutputUUID": u, "Type": "ActionOutput", "OutputName": name},
            "WFSerializationType": "WFTextTokenAttachment"}


def tok(u, name):
    return {"Value": {"string": "￼", "attachmentsByRange": {"{0, 1}": {"OutputUUID": u, "Type": "ActionOutput",
                                                                          "OutputName": name}}},
            "WFSerializationType": "WFTextTokenString"}


def main():
    out_dir = sys.argv[1]
    A, P, T, N = U(), U(), U(), U()
    actions = [
        {"WFWorkflowActionIdentifier": "is.workflow.actions.detect.dictionary", "WFWorkflowActionParameters": {
            "UUID": A, "WFInput": {"Value": {"Type": "ExtensionInput"}, "WFSerializationType": "WFTextTokenAttachment"}}},
        {"WFWorkflowActionIdentifier": "is.workflow.actions.getvalueforkey", "WFWorkflowActionParameters": {
            "UUID": P, "WFDictionaryKey": "phone", "WFInput": var(A, "Dictionary")}},
        {"WFWorkflowActionIdentifier": "is.workflow.actions.getvalueforkey", "WFWorkflowActionParameters": {
            "UUID": T, "WFDictionaryKey": "text", "WFInput": var(A, "Dictionary")}},
        {"WFWorkflowActionIdentifier": "is.workflow.actions.phonenumber", "WFWorkflowActionParameters": {
            "UUID": N, "WFPhoneNumber": tok(P, "Dictionary Value")}},
        {"WFWorkflowActionIdentifier": "is.workflow.actions.sendmessage", "WFWorkflowActionParameters": {
            "UUID": U(),
            "IntentAppDefinition": {"BundleIdentifier": "net.whatsapp.WhatsApp", "Name": "WhatsApp",
                                    "TeamIdentifier": "57T9237FN3"},
            "WFSendMessageActionRecipients": var(N, "Phone Number"),
            "WFSendMessageContent": tok(T, "Dictionary Value"),
            "ShowWhenRun": False}},
    ]
    wf = {"WFWorkflowClientVersion": "2700", "WFWorkflowMinimumClientVersion": 900,
          "WFWorkflowMinimumClientVersionString": "900",
          "WFWorkflowIcon": {"WFWorkflowIconStartColor": 4292093695, "WFWorkflowIconGlyphNumber": 59511},
          "WFWorkflowImportQuestions": [], "WFWorkflowTypes": [], "WFWorkflowHasShortcutInputVariables": True,
          "WFWorkflowInputContentItemClasses": ["WFDictionaryContentItem", "WFStringContentItem",
                                                "WFGenericFileContentItem"],
          "WFWorkflowOutputContentItemClasses": [], "WFWorkflowActions": actions}
    unsigned = os.path.join(out_dir, f"{NAME}.unsigned.shortcut")  # `shortcuts sign` needs the .shortcut extension
    signed = os.path.join(out_dir, f"{NAME}.shortcut")
    with open(unsigned, "wb") as f:
        plistlib.dump(wf, f, fmt=plistlib.FMT_BINARY)
    subprocess.run(["shortcuts", "sign", "-i", unsigned, "-o", signed], check=True)
    print(signed)


if __name__ == "__main__":
    main()
