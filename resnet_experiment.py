"""Offline ResNet-18 benchmark and Grad-CAM generator; requires torch/torchvision."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

import model


def backbone():
    import torch
    from torchvision.models import resnet18, ResNet18_Weights

    torch.set_num_threads(min(4,torch.get_num_threads()))
    weights = ResNet18_Weights.IMAGENET1K_V1
    net = resnet18(weights=weights).eval()
    net.fc = torch.nn.Identity()
    return net, weights.transforms()


def input_tensor(path, transform):
    with Image.open(path) as im:
        if im.width * im.height > 24_000_000:
            raise ValueError("Image exceeds 24 megapixels.")
        return transform(ImageOps.exif_transpose(im).convert("RGB"))


def _activations(net, tensor):
    # This reproduces torchvision ResNet.forward through layer4 exactly.
    value = net.maxpool(net.relu(net.bn1(net.conv1(tensor))))
    return net.layer4(net.layer3(net.layer2(net.layer1(value))))


def gradcam(path, destination, net, transform, head):
    """Class-specific derivative of the fitted linear-head logit vs layer4."""
    import torch

    tensor = input_tensor(path, transform).unsqueeze(0)
    with torch.no_grad():
        activation = _activations(net,tensor)
    activation.requires_grad_()
    features = net.avgpool(activation).flatten(1)
    cast = lambda field: torch.as_tensor(head[field],dtype=features.dtype)
    logits = ((features-cast("mean"))/cast("scale")) @ cast("coef").T + cast("intercept")
    index = int(logits.argmax(1).item())
    gradients, = torch.autograd.grad(logits[0,index],activation)
    cam = torch.relu((gradients.mean((2,3),keepdim=True)*activation).sum(dim=1,keepdim=True))
    positive = bool(cam.max().item()>0)
    cam = cam / cam.max().clamp_min(1e-12)
    cam = torch.nn.functional.interpolate(cam,size=tensor.shape[2:],mode="bilinear",align_corners=False)[0,0].detach().numpy()
    # Overlay on the actual transformed 224px model input (same centre crop).
    base = (tensor[0].permute(1,2,0).numpy()*np.array(transform.std) + np.array(transform.mean)).clip(0,1)
    alpha = 0.65*cam[:,:,None]
    color = np.stack((np.ones_like(cam),1-cam,np.zeros_like(cam)),axis=-1)
    overlay = (base*(1-alpha)+color*alpha).clip(0,1)
    Image.fromarray(np.uint8(255*overlay)).save(destination,quality=86)
    return dict(stage=head["classes"][index],probability=float(torch.softmax(logits.detach(),1)[0,index]),
                positive_activation=positive)


def run(groups):
    import torch
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    net, transform = backbone()
    def embeddings(rows):
        batches = []
        with torch.inference_mode():
            for start in range(0,len(rows),8):
                batch = torch.stack([input_tensor(r["path"],transform) for r in rows[start:start+8]])
                batches.append(net(batch).numpy())
        return np.concatenate(batches)
    train = embeddings(groups["train"])
    scaler = StandardScaler().fit(train)
    classifier = LogisticRegression(C=0.2,class_weight="balanced",max_iter=1000)
    classifier.fit(scaler.transform(train),[r["stage"] for r in groups["train"]])
    if len(classifier.classes_)<3:
        raise ValueError("This multiclass ResNet benchmark requires at least three training stages.")
    predicted = classifier.predict(scaler.transform(embeddings(groups["test"])))
    head = dict(model._parameters(scaler,classifier),classes=classifier.classes_.tolist())
    model._save("resnet_head.json",head)
    directory = model.ARTIFACTS/"gradcam"
    directory.mkdir(exist_ok=True)
    examples = []
    for row in json.loads((model.ROOT/"samples.json").read_text(encoding="utf-8-sig")):
        image = model.ROOT/row["image"]
        target = directory/(image.stem+".jpg")
        out = gradcam(image,target,net,transform,head)
        examples.append(dict(out, storm=row["storm"], time=row["time"],recorded=row["stage_code"],
                             image=row["image"],overlay=target.relative_to(model.ROOT).as_posix()))
    return dict(status="Evaluated",detail="Frozen ImageNet-1K ResNet-18 with a class-balanced linear classifier on 512-dimensional pooled embeddings. Grad-CAM uses gradients of the predicted class logit at layer4.",
                weights="ResNet18_Weights.IMAGENET1K_V1", examples=examples),predicted


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    trained = model._artifact("resnet_head.json")
    if trained is None:
        parser.error("Fit the comparative model with python research.py --resnet first.")
    net, transform = backbone()
    print(json.dumps(gradcam(args.image,args.output,net,transform,trained)))

