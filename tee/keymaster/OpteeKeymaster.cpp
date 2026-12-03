/*
 * Copyright 2018 The Android Open Source Project
 * Copyright (C) 2017 GlobalLogic
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

#define LOG_TAG "optee_keymaster_hal"
#include <android-base/logging.h>
#include <android-base/properties.h>

#include <array>
#include <cctype>
#include <cstring>
#include <string>
#include <vector>

#include <keymaster/android_keymaster_messages.h>
#include <keymaster/keymaster_configuration.h>
#include <optee_keymaster/OpteeKeymaster.h>
#include <optee_keymaster/ipc/optee_keymaster_ipc.h>

namespace keymaster {

namespace {

inline uint8_t* AppendU32(uint8_t* buf, const uint8_t* end, uint32_t value) {
    if (buf + sizeof(value) <= end) {
        memcpy(buf, &value, sizeof(value));
        return buf + sizeof(value);
    }
    return buf;
}

class OpteeConfigureBootPatchlevelRequest : public Serializable {
  public:
    uint32_t boot_patchlevel = 0;

    size_t SerializedSize() const override { return sizeof(boot_patchlevel); }
    uint8_t* Serialize(uint8_t* buf, const uint8_t* end) const override {
        return AppendU32(buf, end, boot_patchlevel);
    }
    bool Deserialize(const uint8_t** /* buf_ptr */, const uint8_t* /* end */) override {
        return false;
    }
};

class OpteeSetBootParamsRequest : public Serializable {
  public:
    uint32_t os_version = 0;
    uint32_t os_patchlevel = 0;
    uint32_t device_locked = 0;
    uint32_t verified_boot_state = 2; /* Unverified / orange */
    std::vector<uint8_t> verified_boot_key;
    std::vector<uint8_t> verified_boot_hash;

    size_t SerializedSize() const override {
        return sizeof(os_version) + sizeof(os_patchlevel) + sizeof(device_locked) +
               sizeof(verified_boot_state) + sizeof(uint32_t) + verified_boot_key.size() +
               sizeof(uint32_t) + verified_boot_hash.size();
    }

    uint8_t* Serialize(uint8_t* buf, const uint8_t* end) const override {
        buf = AppendU32(buf, end, os_version);
        buf = AppendU32(buf, end, os_patchlevel);
        buf = AppendU32(buf, end, device_locked);
        buf = AppendU32(buf, end, verified_boot_state);
        buf = AppendU32(buf, end, static_cast<uint32_t>(verified_boot_key.size()));
        if (!verified_boot_key.empty() && buf + verified_boot_key.size() <= end) {
            memcpy(buf, verified_boot_key.data(), verified_boot_key.size());
            buf += verified_boot_key.size();
        }
        buf = AppendU32(buf, end, static_cast<uint32_t>(verified_boot_hash.size()));
        if (!verified_boot_hash.empty() && buf + verified_boot_hash.size() <= end) {
            memcpy(buf, verified_boot_hash.data(), verified_boot_hash.size());
            buf += verified_boot_hash.size();
        }
        return buf;
    }

    bool Deserialize(const uint8_t** /* buf_ptr */, const uint8_t* /* end */) override {
        return false;
    }
};

uint32_t ParsePatchlevelYyyymmdd(const std::string& prop) {
    if (prop.size() < 10 || prop[4] != '-' || prop[7] != '-') return 0;
    std::string digits;
    digits.reserve(8);
    for (size_t i = 0; i < 10; ++i) {
        if (i == 4 || i == 7) continue;
        if (!std::isdigit(static_cast<unsigned char>(prop[i]))) return 0;
        digits.push_back(prop[i]);
    }
    return static_cast<uint32_t>(std::stoul(digits));
}

uint32_t ResolveBootPatchlevel() {
    static constexpr const char* kProps[] = {
            "ro.bootimage.build.security_patch",
            "ro.vendor.build.security_patch",
            "ro.build.version.security_patch",
    };
    for (const char* prop : kProps) {
        uint32_t val = ParsePatchlevelYyyymmdd(android::base::GetProperty(prop, ""));
        if (val != 0) return val;
    }
    return 0;
}

bool ParseHex32(const std::string& hex, std::vector<uint8_t>* out) {
    if (hex.size() != 64) return false;
    std::vector<uint8_t> decoded(32);
    for (size_t i = 0; i < 32; ++i) {
        char hi = hex[2 * i];
        char lo = hex[2 * i + 1];
        if (!std::isxdigit(static_cast<unsigned char>(hi)) ||
            !std::isxdigit(static_cast<unsigned char>(lo))) {
            return false;
        }
        auto hexVal = [](char c) -> uint8_t {
            if (c >= '0' && c <= '9') return static_cast<uint8_t>(c - '0');
            if (c >= 'a' && c <= 'f') return static_cast<uint8_t>(c - 'a' + 10);
            return static_cast<uint8_t>(c - 'A' + 10);
        };
        decoded[i] = static_cast<uint8_t>((hexVal(hi) << 4) | hexVal(lo));
    }
    *out = std::move(decoded);
    return true;
}

uint32_t ResolveVerifiedBootState(const std::string& state) {
    if (state == "green") return 0;
    if (state == "yellow") return 1;
    if (state == "orange") return 2;
    if (state == "red") return 3;
    return 2; /* Unverified default when bootloader is unlocked */
}

}  // namespace

int OpteeKeymaster::Initialize(KmVersion version) {
    int err;

    LOG(INFO) << "Initializing OpteeKeymaster as KmVersion: " << (int)version;

    err = optee_keymaster_connect();
    if (err) {
        LOG(ERROR) << "Failed to connect to optee keymaster (1st try)" << err;
        return err;
    }

    // Try GetVersion2 first.
    GetVersion2Request versionReq;
    versionReq.max_message_version = MessageVersion(version);
    GetVersion2Response versionRsp = GetVersion2(versionReq);
    if (versionRsp.error != KM_ERROR_OK) {
        LOG(WARNING) << "TA appears not to support GetVersion2, falling back (err = "
                     << versionRsp.error << ")";

        err = optee_keymaster_connect();
        if (err) {
            LOG(FATAL) << "Failed to connect to optee keymaster (2nd try) " << err;
            return err;
        }

        GetVersionRequest versionReq;
        GetVersionResponse versionRsp;
        GetVersion(versionReq, &versionRsp);
        if (versionRsp.error != KM_ERROR_OK) {
            LOG(FATAL) << "Failed to get TA version " << versionRsp.error;
            return -1;
        } else {
            keymaster_error_t error;
            message_version_ = NegotiateMessageVersion(versionRsp, &error);
            if (error != KM_ERROR_OK) {
                LOG(FATAL) << "Failed to negotiate message version " << error;
                return -1;
            }
        }
    } else {
        message_version_ = NegotiateMessageVersion(versionReq, versionRsp);
    }

    ConfigureRequest req(message_version());
    req.os_version = GetOsVersion();
    req.os_patchlevel = GetOsPatchlevel();

    ConfigureResponse rsp(message_version());
    Configure(req, &rsp);

    if (rsp.error != KM_ERROR_OK) {
        LOG(FATAL) << "Failed to configure keymaster " << rsp.error;
        return -1;
    }

    // Set the vendor patchlevel to value retrieved from system property (which
    // requires SELinux permission).
    ConfigureVendorPatchlevelRequest vendor_req(message_version());
    vendor_req.vendor_patchlevel = GetVendorPatchlevel();
    ConfigureVendorPatchlevelResponse vendor_rsp = ConfigureVendorPatchlevel(vendor_req);
    if (vendor_rsp.error != KM_ERROR_OK) {
        LOG(ERROR) << "Failed to configure keymaster vendor patchlevel: " << vendor_rsp.error;
        // Don't fail if this message isn't understood.
    }

    uint32_t boot_patchlevel = ResolveBootPatchlevel();
    if (boot_patchlevel != 0) {
        OpteeConfigureBootPatchlevelRequest boot_req;
        boot_req.boot_patchlevel = boot_patchlevel;
        ConfigureVendorPatchlevelResponse boot_rsp(message_version());
        keymaster_error_t boot_err =
                optee_keymaster_send(KM_CONFIGURE_BOOT_PATCHLEVEL, boot_req, &boot_rsp);
        if (boot_err != KM_ERROR_OK) {
            LOG(WARNING) << "Failed to configure keymaster boot patchlevel: " << boot_err;
        }
    }

    OpteeSetBootParamsRequest boot_params_req;
    boot_params_req.os_version = req.os_version;
    boot_params_req.os_patchlevel = req.os_patchlevel;
    std::string dev_state = android::base::GetProperty("ro.boot.vbmeta.device_state", "unlocked");
    boot_params_req.device_locked = (dev_state == "locked") ? 1U : 0U;
    std::string vb_state = android::base::GetProperty("ro.boot.verifiedbootstate", "orange");
    boot_params_req.verified_boot_state = ResolveVerifiedBootState(vb_state);

    /* SHA-256 of AOSP testkey AVB public key (520 bytes) as deterministic fallback */
    static constexpr std::array<uint8_t, 32> kAospTestKeyDigest = {
            0x22, 0xde, 0x39, 0x94, 0x53, 0x21, 0x96, 0xf6, 0x1c, 0x03, 0x9e,
            0x90, 0x26, 0x0d, 0x78, 0xa9, 0x3a, 0x4c, 0x57, 0x36, 0x2c, 0x7e,
            0x78, 0x9b, 0xe9, 0x28, 0x03, 0x6e, 0x80, 0xb7, 0x7c, 0x8c,
    };
    if (!ParseHex32(android::base::GetProperty("ro.boot.vbmeta.public_key_digest", ""),
                    &boot_params_req.verified_boot_key)) {
        boot_params_req.verified_boot_key.assign(kAospTestKeyDigest.begin(),
                                                 kAospTestKeyDigest.end());
    }
    if (!ParseHex32(android::base::GetProperty("ro.boot.vbmeta.digest", ""),
                    &boot_params_req.verified_boot_hash)) {
        boot_params_req.verified_boot_hash.assign(32, 0);
    }

    ConfigureVendorPatchlevelResponse boot_params_rsp(message_version());
    keymaster_error_t bp_err =
            optee_keymaster_send(KM_SET_BOOT_PARAMS, boot_params_req, &boot_params_rsp);
    if (bp_err != KM_ERROR_OK) {
        LOG(WARNING) << "Failed to set keymaster boot params: " << bp_err;
    }

    return 0;
}

OpteeKeymaster::OpteeKeymaster() {}

OpteeKeymaster::~OpteeKeymaster() {
    optee_keymaster_disconnect();
}

static void ForwardCommand(enum keymaster_command command, const KeymasterMessage& req,
                           KeymasterResponse* rsp) {
    keymaster_error_t err;
    err = optee_keymaster_send(command, req, rsp);
    if (err != KM_ERROR_OK) {
        LOG(ERROR) << "Cmd " << command << " returned error: " << err;
        rsp->error = err;
    }
}

void OpteeKeymaster::GetVersion(const GetVersionRequest& request, GetVersionResponse* response) {
    ForwardCommand(KM_GET_VERSION, request, response);
}

void OpteeKeymaster::SupportedAlgorithms(const SupportedAlgorithmsRequest& request,
                                          SupportedAlgorithmsResponse* response) {
    ForwardCommand(KM_GET_SUPPORTED_ALGORITHMS, request, response);
}

void OpteeKeymaster::SupportedBlockModes(const SupportedBlockModesRequest& request,
                                          SupportedBlockModesResponse* response) {
    ForwardCommand(KM_GET_SUPPORTED_BLOCK_MODES, request, response);
}

void OpteeKeymaster::SupportedPaddingModes(const SupportedPaddingModesRequest& request,
                                            SupportedPaddingModesResponse* response) {
    ForwardCommand(KM_GET_SUPPORTED_PADDING_MODES, request, response);
}

void OpteeKeymaster::SupportedDigests(const SupportedDigestsRequest& request,
                                       SupportedDigestsResponse* response) {
    ForwardCommand(KM_GET_SUPPORTED_DIGESTS, request, response);
}

void OpteeKeymaster::SupportedImportFormats(const SupportedImportFormatsRequest& request,
                                             SupportedImportFormatsResponse* response) {
    ForwardCommand(KM_GET_SUPPORTED_IMPORT_FORMATS, request, response);
}

void OpteeKeymaster::SupportedExportFormats(const SupportedExportFormatsRequest& request,
                                             SupportedExportFormatsResponse* response) {
    ForwardCommand(KM_GET_SUPPORTED_EXPORT_FORMATS, request, response);
}

void OpteeKeymaster::AddRngEntropy(const AddEntropyRequest& request,
                                    AddEntropyResponse* response) {
    ForwardCommand(KM_ADD_RNG_ENTROPY, request, response);
}

void OpteeKeymaster::Configure(const ConfigureRequest& request, ConfigureResponse* response) {
    ForwardCommand(KM_CONFIGURE, request, response);
}

void OpteeKeymaster::GenerateKey(const GenerateKeyRequest& request,
                                  GenerateKeyResponse* response) {
    if (message_version_ < 4) {
        // Pre-KeyMint we need to add TAG_CREATION_DATETIME if not provided by the caller.
        GenerateKeyRequest datedRequest(request.message_version);
        datedRequest.key_description = request.key_description;

        if (!request.key_description.Contains(TAG_CREATION_DATETIME)) {
            datedRequest.key_description.push_back(TAG_CREATION_DATETIME, java_time(time(NULL)));
        }

        ForwardCommand(KM_GENERATE_KEY, datedRequest, response);
    } else {
        ForwardCommand(KM_GENERATE_KEY, request, response);
    }
}

void OpteeKeymaster::GenerateRkpKey(const GenerateRkpKeyRequest& request,
                                     GenerateRkpKeyResponse* response) {
    ForwardCommand(KM_GENERATE_RKP_KEY, request, response);
}

void OpteeKeymaster::GenerateCsr(const GenerateCsrRequest& request,
                                  GenerateCsrResponse* response) {
    ForwardCommand(KM_GENERATE_CSR, request, response);
}

void OpteeKeymaster::GenerateCsrV2(const GenerateCsrV2Request& request,
                                    GenerateCsrV2Response* response) {
    ForwardCommand(KM_GENERATE_CSR_V2, request, response);
}

void OpteeKeymaster::GetKeyCharacteristics(const GetKeyCharacteristicsRequest& request,
                                            GetKeyCharacteristicsResponse* response) {
    ForwardCommand(KM_GET_KEY_CHARACTERISTICS, request, response);
}

void OpteeKeymaster::ImportKey(const ImportKeyRequest& request, ImportKeyResponse* response) {
    ForwardCommand(KM_IMPORT_KEY, request, response);
}

void OpteeKeymaster::ImportWrappedKey(const ImportWrappedKeyRequest& request,
                                       ImportWrappedKeyResponse* response) {
    ForwardCommand(KM_IMPORT_WRAPPED_KEY, request, response);
}

void OpteeKeymaster::ExportKey(const ExportKeyRequest& request, ExportKeyResponse* response) {
    ForwardCommand(KM_EXPORT_KEY, request, response);
}

void OpteeKeymaster::AttestKey(const AttestKeyRequest& request, AttestKeyResponse* response) {
    ForwardCommand(KM_ATTEST_KEY, request, response);
}

void OpteeKeymaster::SelfSignCert(const AttestKeyRequest& request, AttestKeyResponse* response) {
    ForwardCommand(KM_SELF_SIGN_CERT, request, response);
}

void OpteeKeymaster::UpgradeKey(const UpgradeKeyRequest& request, UpgradeKeyResponse* response) {
    ForwardCommand(KM_UPGRADE_KEY, request, response);
}

void OpteeKeymaster::DeleteKey(const DeleteKeyRequest& request, DeleteKeyResponse* response) {
    ForwardCommand(KM_DELETE_KEY, request, response);
}

void OpteeKeymaster::DeleteAllKeys(const DeleteAllKeysRequest& request,
                                    DeleteAllKeysResponse* response) {
    ForwardCommand(KM_DELETE_ALL_KEYS, request, response);
}

void OpteeKeymaster::BeginOperation(const BeginOperationRequest& request,
                                     BeginOperationResponse* response) {
    ForwardCommand(KM_BEGIN_OPERATION, request, response);
}

void OpteeKeymaster::UpdateOperation(const UpdateOperationRequest& request,
                                      UpdateOperationResponse* response) {
    ForwardCommand(KM_UPDATE_OPERATION, request, response);
}

void OpteeKeymaster::FinishOperation(const FinishOperationRequest& request,
                                      FinishOperationResponse* response) {
    ForwardCommand(KM_FINISH_OPERATION, request, response);
}

void OpteeKeymaster::AbortOperation(const AbortOperationRequest& request,
                                     AbortOperationResponse* response) {
    ForwardCommand(KM_ABORT_OPERATION, request, response);
}

GetHmacSharingParametersResponse OpteeKeymaster::GetHmacSharingParameters() {
    GetHmacSharingParametersRequest request(message_version());
    GetHmacSharingParametersResponse response(message_version());
    ForwardCommand(KM_GET_HMAC_SHARING_PARAMETERS, request, &response);
    return response;
}

ComputeSharedHmacResponse OpteeKeymaster::ComputeSharedHmac(
        const ComputeSharedHmacRequest& request) {
    ComputeSharedHmacResponse response(message_version());
    ForwardCommand(KM_COMPUTE_SHARED_HMAC, request, &response);
    return response;
}

VerifyAuthorizationResponse OpteeKeymaster::VerifyAuthorization(
        const VerifyAuthorizationRequest& request) {
    VerifyAuthorizationResponse response(message_version());
    ForwardCommand(KM_VERIFY_AUTHORIZATION, request, &response);
    return response;
}

GetVersion2Response OpteeKeymaster::GetVersion2(const GetVersion2Request& request) {
    GetVersion2Response response(message_version());
    ForwardCommand(KM_GET_VERSION_2, request, &response);
    return response;
}

EarlyBootEndedResponse OpteeKeymaster::EarlyBootEnded() {
    EarlyBootEndedResponse response(message_version());
    ForwardCommand(KM_EARLY_BOOT_ENDED, EarlyBootEndedRequest(message_version()), &response);
    return response;
}

DeviceLockedResponse OpteeKeymaster::DeviceLocked(const DeviceLockedRequest& request) {
    DeviceLockedResponse response(message_version());
    ForwardCommand(KM_DEVICE_LOCKED, request, &response);
    return response;
}

ConfigureVendorPatchlevelResponse OpteeKeymaster::ConfigureVendorPatchlevel(
        const ConfigureVendorPatchlevelRequest& request) {
    ConfigureVendorPatchlevelResponse response(message_version());
    ForwardCommand(KM_CONFIGURE_VENDOR_PATCHLEVEL, request, &response);
    return response;
}

GetRootOfTrustResponse OpteeKeymaster::GetRootOfTrust(const GetRootOfTrustRequest& request) {
    GetRootOfTrustResponse response(message_version());
    ForwardCommand(KM_GET_ROOT_OF_TRUST, request, &response);
    return response;
}

GetHwInfoResponse OpteeKeymaster::GetHwInfo() {
    GetHwInfoResponse response(message_version());
    ForwardCommand(KM_GET_HW_INFO, GetHwInfoRequest(message_version()), &response);
    return response;
}

SetAdditionalAttestationInfoResponse OpteeKeymaster::SetAdditionalAttestationInfo(
        const SetAdditionalAttestationInfoRequest& request) {
    SetAdditionalAttestationInfoResponse response(message_version());
    ForwardCommand(KM_SET_ADDITIONAL_ATTESTATION_INFO, request, &response);
    return response;
}

}  // namespace keymaster
